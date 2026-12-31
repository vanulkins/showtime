"""CPU image-space backdrop approximation for effect views and corner masks."""

import numpy as np
from PIL import Image, ImageFilter, ImageEnhance


def radii(node, scale):
    values = node.get("corners", [node["radius"]] * 4)
    if len(values) != 4:
        raise ValueError("Expected four corner radii")
    return [max(0, float(v) * scale) for v in values]


def _distance(x, y, rect, corners):
    """Signed distance to a rounded rectangle, in pixel-center coordinates."""
    l, t, w, h = rect
    u = x - np.float32(l + w / 2)
    v = y - np.float32(t + h / 2)
    limit = min(w, h) * 0.5
    tl, tr, br, bl = (np.float32(min(limit, i)) for i in corners)
    radius = np.where(v < 0, np.where(u < 0, tl, tr), np.where(u < 0, bl, br))
    dx = np.abs(u) - np.float32(w * 0.5) + radius
    dy = np.abs(v) - np.float32(h * 0.5) + radius
    return (
        np.hypot(np.maximum(dx, 0), np.maximum(dy, 0))
        + np.minimum(np.maximum(dx, dy), 0)
        - radius
    )


def _plane(size, shapes, spacing):
    w, h = size
    x = np.arange(w, dtype=np.float32)[None, :] + 0.5
    # Limit temporary storage even for large source crops.
    for top in range(0, h, 64):
        end = min(top + 64, h)
        y = np.arange(top - 1, end + 1, dtype=np.float32)[:, None] + 0.5
        distance = None
        for rect, rs in shapes:
            step = _distance(x, y, rect, rs)
            if distance is None:
                distance = step
            elif spacing <= 0:
                distance = np.minimum(distance, step)
            else:
                k = np.float32(2 * spacing)
                blend = np.maximum(k - np.abs(step - distance), 0) / k
                distance = np.minimum(distance, step) - 0.25 * k * blend * blend
        yield top, end, distance


def mask(size, corners):
    w, h = size
    buf = np.empty((h, w), np.uint8)
    for top, end, distance in _plane(size, [((0, 0, w, h), corners)], 0):
        buf[top:end] = np.rint(np.clip(0.5 - distance[1:-1], 0, 1) * 255).astype(
            np.uint8
        )
    return Image.fromarray(buf)


def cluster(root, scale, size):
    """Resolve equal-material descendants in a glass container onto one plane."""
    if "glassSpacing" not in root or not root["children"]:
        return None
    elements = []

    def visit(node, x, y):
        if (
            node.get("hidden")
            or node.get("alpha", 1) != 1
            or "transform" in node
            or "projection" in node
            or "glassSpacing" in node
        ):
            return
        l, t, w, h = node["frame"]
        x += l
        y += t
        if "glass" in node and min(w, h) > 0:
            elements.append(
                (
                    node,
                    ((x * scale, y * scale, w * scale, h * scale), radii(node, scale)),
                )
            )
            return
        ox, oy = node.get("origin", (0, 0))
        for child in node["children"]:
            visit(child, x - ox, y - oy)

    for child in root["children"]:
        visit(child, 0, 0)
    if len(elements) < 2 or len(elements) > 32:
        return None
    effect = elements[0][0]["glass"]
    if any(n["glass"] != effect for n, _ in elements):
        return None
    if any(
        l < 0 or t < 0 or l + w > size[0] + 1 or t + h > size[1] + 1
        for _, ((l, t, w, h), _) in elements
    ):
        return None
    return effect, [shape for _, shape in elements], {id(n) for n, _ in elements}


def glass(backings, rect, scale, parameters, shapes, spacing=0):
    """Refract only the underlying layers. Leave text and controls sharp."""
    left, top, w, h = rect
    dark = parameters["dark"]
    clear = parameters["clear"]
    sigma = scale * (1.6 if clear else 8)
    pad = max(2, round(sigma * 2))
    bounds = (left - pad, top - pad, left + w + pad, top + h + pad)
    base = Image.new("RGBA", (w + 2 * pad, h + 2 * pad))
    for backing in backings:
        base.alpha_composite(backing.crop(bounds))
    softened = (
        base.convert("RGBa").filter(ImageFilter.GaussianBlur(sigma)).convert("RGBA")
    )
    del base
    backdrop = np.asarray(ImageEnhance.Color(softened).enhance(1.05 if clear else 1.28))
    result = np.empty((h, w, 4), np.uint8)
    tint = np.clip(np.array(parameters.get("tint", [0, 0, 0, 0]), np.float32), 0, 1)
    mix = np.float32(0.6 * tint[3])
    weight = np.float32(0.065 if clear else (0.46 if dark else 0.49))
    grey = np.float32(24 if dark else 253)
    index = np.arange(w, dtype=np.float32)[None, :]
    for start, end, field in _plane((w, h), shapes, spacing):
        dy = np.gradient(field, axis=0)
        dx = np.gradient(field, axis=1) if w > 1 else np.zeros_like(field)
        nx, ny = dx[1:-1], dy[1:-1]
        d = field[1:-1]
        depth = np.maximum(-d, 0) / scale
        lens = np.exp(-depth / 4.5) * (scale * 3.2)
        # Interpolate premultiplied samples across the beveled edge.
        u = np.clip(index + pad - nx * lens, 0, backdrop.shape[1] - 1.01)
        v = np.clip(
            np.arange(start, end, dtype=np.float32)[:, None] + pad - ny * lens,
            0,
            backdrop.shape[0] - 1.01,
        )
        ix, iy = u.astype(np.int32), v.astype(np.int32)
        a, b = (u - ix).astype(np.float32), (v - iy).astype(np.float32)
        rgb = np.zeros((end - start, w, 4), np.float32)
        for sx, sy, c in (
            (0, 0, (1 - a) * (1 - b)),
            (1, 0, a * (1 - b)),
            (0, 1, (1 - a) * b),
            (1, 1, a * b),
        ):
            sample = backdrop[iy + sy, ix + sx].astype(np.float32)
            sample[:, :, :3] *= sample[:, :, 3:] * np.float32(1 / 255)
            rgb += sample * c[:, :, None]
        rgb[:, :, :3] *= np.float32(255) / np.maximum(1, rgb[:, :, 3:])
        rgb[:, :, :3] = (rgb[:, :, :3] * (1 - weight) + grey * weight) * (
            1 - mix
        ) + 255 * tint[:3] * mix
        rim = np.exp(-depth / 0.63) * (0.22 + 0.52 * np.square(0.52 * nx + 0.85 * ny))
        rgb[:, :, :3] += (255 - rgb[:, :, :3]) * rim[:, :, None]
        rgb[:, :, 3] = (
            rgb[:, :, 3] + (255 - rgb[:, :, 3]) * (weight + rim * (1 - weight))
        ) * np.clip(0.5 - d, 0, 1)
        result[start:end] = np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)
    return Image.fromarray(result)
