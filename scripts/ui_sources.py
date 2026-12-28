"""Register captures or Git-backed components before adding the proposed feature."""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageOps

import repo_ui
from media_io import save_json, sha256

INDEX = "ui-sources"
ORIGINS = ("user", "official", "native", "repository", "portable")


def register(folder, app, screens, repository=None, revision=None, checkout=None):
    """Import captures and compose source-backed screens into a new reference set."""
    folder = Path(folder).resolve()
    if not isinstance(app, str) or not app.strip() or not screens:
        raise ValueError("Provide the app and each required state")
    if repository is not None or revision is not None:
        if not repository or not re.fullmatch(r"[a-fA-F0-9]{7,64}", revision or ""):
            raise ValueError("Provide both the repository and pinned revision")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / INDEX
    if target.exists():
        raise ValueError("UI sources already exist. Keep them intact and use a new run for new sources.")
    if any(screen.get("origin") == "repository" for screen in screens):
        # The scene generator may have replaced Python functions in its own process.
        # Only pass data across this boundary. Do not import project adapters.
        worker = ("import sys,json; sys.path.insert(0,sys.argv[1]); "
                  "from ui_sources import _register; "
                  "_register(**json.load(sys.stdin))")
        payload = dict(folder=str(folder), app=app, screens=screens, repository=repository,
                       revision=revision, checkout=str(Path(checkout).resolve()) if checkout else None)
        result = subprocess.run([sys.executable, "-I", "-B", "-c", worker, str(Path(__file__).resolve().parent)],
                                input=json.dumps(payload, default=str), text=True, capture_output=True)
        if result.returncode:
            raise ValueError(result.stderr.strip().splitlines()[-1] if result.stderr.strip()
                             else "Independent source rendering failed")
        return registered(folder)
    return _register(folder, app, screens, repository, revision, checkout)


def _register(folder, app, screens, repository, revision, checkout):
    folder = Path(folder)
    target = folder / INDEX
    entries = {}
    hashes = {}
    repo = None
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp) / INDEX
        stage.mkdir()
        for screen in screens:
            name = screen.get("name")
            if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+", name) or name in entries:
                raise ValueError("Give each screen a unique id using letters, digits, - or _")
            source = screen.get("origin")
            if repository and source == "official":
                raise ValueError(f"{name}: repository projects cannot use promotional stills. Render from pinned code")
            if source not in ORIGINS:
                raise ValueError(f"{name}: use repository, native, official or user")
            dest = stage / (name + ".png")
            if source == "repository":
                if repo is None:
                    repo = repo_ui.Checkout(checkout, repository, revision)
                info = repo_ui.compose(repo, screen, dest, folder)
            else:
                if not isinstance(screen.get("file"), str) or not screen["file"].strip():
                    raise ValueError(f"{name}: missing original file")
                src = Path(screen["file"]).expanduser().resolve()
                if folder in src.parents or not src.is_file():
                    raise ValueError(f"{name}: provide the original outside the run, never a scene output")
                if src not in hashes:
                    hashes[src] = sha256(src)
                info = dict(origin=source, filename=src.name, source_sha256=hashes[src])
                if "seconds" in screen:
                    seconds = screen["seconds"]
                    if (type(seconds) not in (int, float) or not math.isfinite(seconds)
                            or seconds < 0 or src.suffix.lower() not in (".mov", ".mp4", ".mkv", ".webm", ".m4v")):
                        raise ValueError(f"{name}: specify a valid recording and time in seconds")
                    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1",
                                    "-filter_threads", "1", "-ss", str(seconds), "-i", str(src),
                                    "-frames:v", "1", "-threads", "1", "-map_metadata", "-1", str(dest)],
                                   check=True)
                    if not dest.is_file():
                        raise ValueError(f"{name}: no frame at {seconds}s")
                    info["seconds"] = seconds
                else:
                    with Image.open(src) as raw:
                        rgb = ImageOps.exif_transpose(raw).convert("RGB")
                        rgb.info.clear()
                        rgb.save(dest)
            info.update(reference=f"{INDEX}/{dest.name}", sha256=sha256(dest))
            entries[name] = info
        manifest = dict(app=app, screens=entries)
        if repository:
            manifest.update(repository=repository, revision=revision)
        save_json(stage / "index.json", manifest)
        stage.rename(target)
    return manifest


def registered(folder):
    path = folder / INDEX / "index.json"
    if not path.is_file():
        raise ValueError("Missing UI sources. Register each state with scripts/ui_sources.py. "
                         "Without captures use origin=repository and component parts (docs/app-ui.md).")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("screens"), dict) or not data["screens"]:
        raise ValueError("Invalid UI source index")
    for name, entry in data["screens"].items():
        if (not re.fullmatch(r"[a-zA-Z0-9_-]+", name) or not isinstance(entry, dict)
                or entry.get("origin") not in ORIGINS or entry.get("reference") != f"{INDEX}/{name}.png"
                or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("source_sha256")))
                or not re.fullmatch(r"[0-9a-f]{64}", str(entry.get("sha256")))):
            raise ValueError(f"{name}: invalid registered original")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intake", type=Path, help="App and per-state inputs (docs/app-ui.md)")
    parser.add_argument("--run", required=True, type=Path)
    args = parser.parse_args()
    spec = json.loads(args.intake.read_text(encoding="utf-8"))
    if "checkout" in spec:
        spec["checkout"] = str(args.intake.parent / spec["checkout"])
    for item in spec["screens"]:
        if "file" in item:
            item["file"] = str(args.intake.parent / item["file"])
        for part in item.get("parts", []):
            for gift in part.get("gifts", []):
                for key in ("model", "pattern"):
                    gift[key] = str(args.intake.parent / gift[key])
    print(json.dumps(register(args.run, **spec), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError, ImportError, subprocess.SubprocessError) as error:
        sys.exit(f"showtime UI sources: {error}")
