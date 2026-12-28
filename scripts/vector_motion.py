"""Decode the selected model as an animated Showtime layer at source cadence."""

import argparse
import gzip
import json
from pathlib import Path
import tempfile

from media_io import save_json, sha256


def frames(path, out, pixels):
    from rlottie_python import LottieAnimation

    if path.suffix.lower() not in (".tgs", ".json"):
        raise ValueError("Choose a self-contained Lottie JSON or TGS asset")
    with gzip.open(path) if path.suffix.lower() == ".tgs" else path.open("rb") as src:
        data = src.read(16 * 1024 * 1024 + 1)
    if len(data) > 16 * 1024 * 1024:
        raise ValueError("Oversized model")
    obj = json.loads(data)
    if not obj.get("layers") or any(
        a.get("p") or a.get("u") for a in obj.get("assets", [])
    ):
        raise ValueError("Require self-contained vector animation")
    fps = obj["fr"]
    if fps not in (30, 60) or not 16 <= pixels <= 2048:
        raise ValueError("Use a 30 or 60 Hz animation and 16–2048 pixels")
    engine = LottieAnimation.from_data(data.decode())
    # Lottie op is exclusive. Some rlottie versions also expose the out-point.
    count = int(obj["op"] - obj["ip"])
    if engine.lottie_animation_get_totalframe() < count:
        raise ValueError("Truncated animation")
    if not 2 <= count <= 600:
        raise ValueError("Expected an animated vector asset")
    names = []
    hashes = []
    for i in range(count):
        name = f"{i:04d}.png"
        engine.render_pillow_frame(i, width=pixels, height=pixels).save(
            out / name, compress_level=2
        )
        names.append(name)
        hashes.append(sha256(out / name))
    if len(set(hashes)) < 2:
        raise ValueError("Animation produced a still")
    save_json(
        out / "motion.json",
        dict(
            asset=path.name,
            identity=sha256(path),
            sequence=names,
            every=60 // fps,
            frame_sha256=hashes,
            pixels=pixels,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("asset", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pixels", type=int, default=408)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a fresh output directory")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        dest = Path(temp) / "frames"
        dest.mkdir()
        frames(args.asset, dest, args.pixels)
        dest.rename(args.out)
    print(args.out / "motion.json")


if __name__ == "__main__":
    main()
