"""Bounded-memory implementation of the Showtime product stage."""
import math
import subprocess

from PIL import Image, ImageChops, ImageFilter


def backdrop(frame, placements, sigma, peak):
    """Treat simultaneous taps as one glass mask, with padding for blur samples."""
    if not placements:
        return
    l = min(x for x, y, tile in placements)
    t = min(y for x, y, tile in placements)
    r = max(x+tile.width for x, y, tile in placements)
    b = max(y+tile.height for x, y, tile in placements)
    ink = Image.new("RGBA", (r-l, b-t))
    for x, y, tile in placements:
        ink.alpha_composite(tile, (x-l, y-t))
    mask = ink.getchannel("A")
    if sigma:
        pad = math.ceil(4*sigma)
        x0, y0 = max(0, l-pad), max(0, t-pad)
        area = (x0, y0, min(frame.width, r+pad), min(frame.height, b+pad))
        blur = frame.crop(area).filter(ImageFilter.GaussianBlur(sigma))
        blur = blur.crop((l-x0, t-y0, r-x0, b-y0))
        frame.paste(blur, (l, t), mask.point(lambda a: min(255, round(a/peak))))
    frame.paste(ink, (l, t), mask)


def contacts(index, events, sequence, first, width):
    tiles = []
    for event in events:
        offset = index - event["tap_start_frame"]
        if not 0 <= offset < event["sequence_frames"]:
            continue
        with Image.open(sequence % (first + event["source_frame_map"][offset])) as original:
            alpha = original.getchannel("A").resize((width, width), Image.Resampling.BILINEAR)
        box = alpha.getbbox()
        if box:
            tile = Image.new("RGBA", (box[2]-box[0], box[3]-box[1]), tuple(event["tint_rgb"]))
            tile.putalpha(alpha.crop(box))
            x, y = event["canvas_point"]
            tiles.append((round(x-width/2)+box[0], round(y-width/2)+box[1], tile))
    return tiles


def compose(args, config, directory, candidate, geometry, scaled, offset, frames,
            events, sequence, width):
    tap = config["tap"]
    if tap.get("overlay_space") != "stage" or not tap.get("monochrome_rgb"):
        raise ValueError("--server needs the product profile with monochrome stage taps")
    x, y, w, h = geometry["screen"]
    with Image.open(directory/"background.png") as bg, Image.open(directory/"device-layer.png") as device:
        base = Image.alpha_composite(bg.convert("RGBA"), device).convert("RGB")
        area = (x, y, x+w, y+h)
        visible = ImageChops.invert(device.getchannel("A")).crop(area)
    with Image.open(directory/"screen-mask.png") as corners:
        mask = ImageChops.multiply(visible, corners)
    # Convert once to RGB before cropping so even 4:2:0 inputs respect odd coordinates.
    vf = (f"trim=start={args.capture_start},setpts=PTS-STARTPTS,fps=60,"
          f"scale={scaled[0]}:{scaled[1]}:flags=lanczos,format=rgb24,"
          f"crop={w}:{h}:{offset[0]}:{offset[1]},setsar=1")
    common = ["ffmpeg", "-nostdin", "-v", "error", "-filter_threads", "1", "-threads", "1", "-thread_queue_size", "1"]
    read = common + ["-i", str(args.capture), "-map", "0:v:0", "-vf", vf, "-an",
                     "-frames:v", str(frames), "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "-"]
    write = common + ["-f", "rawvideo", "-s", f"{base.width}x{base.height}", "-pix_fmt", "rgb24",
                      "-framerate", "60", "-i", "pipe:0", "-an", "-c:v", "libx264", "-threads", "1",
                      "-preset", args.preset, "-crf", str(args.crf), "-pix_fmt", "yuv420p",
                      "-tune", "zerolatency", "-refs", "2", "-movflags", "+faststart", str(candidate)]
    previous = clean = cached = None
    with subprocess.Popen(read, stdout=subprocess.PIPE) as decoder, \
            subprocess.Popen(write, stdin=subprocess.PIPE) as encoder:
        for index in range(frames):
            data = decoder.stdout.read(w*h*3)
            if len(data) != w*h*3:
                raise ValueError(f"Screen ended at frame {index} of {frames}")
            if data != previous:
                clean = base.copy()
                clean.paste(Image.frombytes("RGB", (w, h), data), (x, y), mask)
                previous, cached = data, None
            tiles = contacts(index, events, sequence, tap["start_number"], width)
            if tiles:
                painted = clean.copy()
                backdrop(painted, tiles, tap.get("backdrop_sigma", 0), tap.get("native_opacity_peak", 128/255))
                encoder.stdin.write(painted.tobytes())
                del painted
            else:
                if cached is None:
                    cached = clean.tobytes()
                encoder.stdin.write(cached)
        encoder.stdin.close()
        if decoder.wait() or encoder.wait():
            raise RuntimeError("Stage decode or encode failed")
