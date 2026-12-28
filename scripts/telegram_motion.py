"""Decode the selected model as an animated Showtime layer at source cadence."""

import argparse
import gzip
import json
from pathlib import Path
import tempfile

from media_io import save_json, sha256
from telegram_media import identity


def frames(gift, media, out, pixels):
    from rlottie_python import LottieAnimation

    path = media / gift["model"]
    if (
        path.suffix != ".tgs"
        or sha256(path) != gift["model_sha256"]
        or not gift.get("details")
        or identity(gift) != gift.get("identity")
    ):
        raise ValueError("Missing or altered model. Restore the exact cached TGS and its metadata")
    with gzip.open(path) as src:
        data = src.read(16 * 1024 * 1024 + 1)
    if len(data) > 16 * 1024 * 1024:
        raise ValueError("Oversized model")
    obj = json.loads(data)
    if not obj.get("layers") or any(a.get("p") or a.get("u") for a in obj.get("assets", [])):
        raise ValueError("Require self-contained vector animation")
    fps = obj["fr"]
    if fps not in (30, 60) or not 16 <= pixels <= 2048:
        raise ValueError("Use a 30 or 60 Hz TGS and 16–2048 pixels")
    engine = LottieAnimation.from_data(data.decode())
    # Lottie op is exclusive. Some rlottie versions also expose the out-point.
    count = int(obj["op"] - obj["ip"])
    if engine.lottie_animation_get_totalframe() < count:
        raise ValueError("Truncated animation")
    if not 2 <= count <= 600:
        raise ValueError("Expected an animated collectible")
    names = []
    hashes = []
    for i in range(count):
        name = f"{i:04d}.png"
        engine.render_pillow_frame(i, width=pixels, height=pixels).save(out / name, compress_level=2)
        names.append(name)
        hashes.append(sha256(out / name))
    if len(set(hashes)) < 2:
        raise ValueError("TGS produced a still")
    save_json(
        out / "motion.json",
        dict(
            url=gift["url"],
            identity=gift["identity"],
            model=gift["model_sha256"],
            sequence=names,
            every=60 // fps,
            frame_sha256=hashes,
            pixels=pixels,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("number", type=int, help="1-based position in gifts.json")
    parser.add_argument("out", type=Path)
    parser.add_argument("--pixels", type=int, default=408)
    args = parser.parse_args()
    gifts = json.loads(args.media.read_text())
    if not 1 <= args.number <= len(gifts) or args.out.exists():
        parser.error("Choose an existing gift and a fresh output directory")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        dest = Path(temp) / "frames"
        dest.mkdir()
        frames(gifts[args.number - 1], args.media.parent, dest, args.pixels)
        dest.rename(args.out)
    print(args.out / "motion.json")


if __name__ == "__main__":
    main()
