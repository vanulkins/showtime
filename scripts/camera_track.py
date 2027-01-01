"""Virtual camera track for layered Showtime plans.

Positions are viewport points, frames are 60 Hz ticks. A pose moves a viewport
focus point to the base screen centre and scales the whole composed phone by
log-interpolated zoom. The track never asks for more pixels than the captured
screen contains, so zooming never enlarges a downscaled frame.
"""
import math
from bisect import bisect_right

from layers import ease, finite

CURVES = ("linear", "step", "smooth", "decelerate", "settle")


class CameraTrack:
    def __init__(self, keys, frames, viewport, base_geometry, scale):
        if not isinstance(keys, list) or not keys:
            raise ValueError("camera needs a non-empty list of keys")
        if type(frames) is not int or frames < 1:
            raise ValueError("camera needs a positive frame count")
        if (not isinstance(viewport, (list, tuple)) or len(viewport) != 2
                or not all(type(v) is int and v > 0 for v in viewport)):
            raise ValueError("Invalid viewport for camera")
        screen = base_geometry.get("screen")
        device = base_geometry.get("device")
        if (not isinstance(screen, (list, tuple)) or len(screen) != 4
                or not all(finite(v) for v in screen) or min(screen[2:]) <= 0):
            raise ValueError("Camera needs positive base screen geometry")
        if type(scale) is not int or scale < 1:
            raise ValueError("Camera needs a positive capture scale")
        self.frames = frames
        self.viewport = (viewport[0], viewport[1])
        self.screen = tuple(float(v) for v in screen)
        self.device = tuple(float(v) for v in device) if device else None
        self.radius = tuple(float(v) for v in base_geometry.get("radius", [0, 0]))
        self.scale = scale
        self.keys = []
        previous = -1
        for key in keys:
            if not isinstance(key, dict):
                raise ValueError("Each camera key must be an object")
            frame = key.get("frame")
            focus = key.get("focus")
            zoom = key.get("zoom")
            curve = key.get("curve", "smooth")
            if (type(frame) is not int or not 0 <= frame < frames or frame <= previous
                    or not isinstance(focus, (list, tuple)) or len(focus) != 2
                    or not all(finite(v) for v in focus)
                    or not finite(zoom) or zoom < 1 or curve not in CURVES):
                raise ValueError(f"Invalid camera key {key}")
            if not 0 <= focus[0] <= self.viewport[0] or not 0 <= focus[1] <= self.viewport[1]:
                raise ValueError(f"Camera focus outside viewport: {focus}")
            width, height = screen[2] * zoom, screen[3] * zoom
            if (width > self.viewport[0] * scale + 1e-6
                    or height > self.viewport[1] * scale + 1e-6):
                raise ValueError(
                    f"Camera zoom {zoom} exceeds capture scale {scale}: "
                    f"{width:.1f}x{height:.1f} px needed, source is "
                    f"{self.viewport[0] * scale}x{self.viewport[1] * scale} px. "
                    "Render the screens at a higher scale")
            self.keys.append((frame, float(focus[0]), float(focus[1]), float(zoom), curve))
            previous = frame
        self._frames = [key[0] for key in self.keys]
        self.max_zoom = max(key[3] for key in self.keys)

    def pose(self, frame):
        if type(frame) is not int or not 0 <= frame < self.frames:
            raise ValueError("Frame outside camera timeline")
        right = bisect_right(self._frames, frame)
        if right == 0:
            key = self.keys[0]
            return key[1], key[2], key[3]
        left = self.keys[right - 1]
        if right == len(self.keys):
            return left[1], left[2], left[3]
        end = self.keys[right]
        t = ease((frame - left[0]) / (end[0] - left[0]), left[4])
        fx = left[1] + (end[1] - left[1]) * t
        fy = left[2] + (end[2] - left[2]) * t
        # Constant zoom rate reads uniformly; endpoints stay exact.
        zoom = math.exp(math.log(left[3]) + (math.log(end[3]) - math.log(left[3])) * t)
        return fx, fy, zoom

    def _scale(self):
        vw, vh = self.viewport
        sx, sy, sw, sh = self.screen
        return sw / vw, sh / vh, sx + sw / 2, sy + sh / 2

    def transform_rect(self, x, y, width, height, frame):
        """Map a base-stage rectangle through the camera pose (float pixels)."""
        fx, fy, zoom = self.pose(frame)
        scale_x, scale_y, cx, cy = self._scale()
        sx, sy, _, _ = self.screen
        left = cx + (x - sx - fx * scale_x) * zoom
        top = cy + (y - sy - fy * scale_y) * zoom
        return [round(left, 4), round(top, 4),
                round(width * zoom, 4), round(height * zoom, 4)]

    def screen_rect(self, frame):
        return self.transform_rect(*self.screen, frame)

    def screen_box(self, frame):
        """Integer screen rectangle in canvas pixels, used for raster and reports."""
        x, y, width, height = self.screen_rect(frame)
        return [round(x), round(y), max(1, round(width)), max(1, round(height))]

    def device_box(self, frame):
        if self.device is None:
            return None
        x, y, width, height = self.transform_rect(*self.device, frame)
        return [round(x), round(y), max(1, round(width)), max(1, round(height))]

    def canvas_point(self, point, frame):
        """Map a viewport point to canvas pixels at a frame."""
        fx, fy, zoom = self.pose(frame)
        scale_x, scale_y, cx, cy = self._scale()
        return (cx + (point[0] - fx) * scale_x * zoom,
                cy + (point[1] - fy) * scale_y * zoom)

    def geometry(self, frames=None):
        """Per-frame poses for reports, GIF camera checks and seam validation."""
        count = self.frames if frames is None else frames
        result = []
        for frame in range(count):
            fx, fy, zoom = self.pose(frame)
            result.append({"frame": frame, "screen": self.screen_box(frame),
                           "focus": [round(fx, 4), round(fy, 4)],
                           "zoom": round(zoom, 6)})
        return result

    def validate_targets(self, events, canvas=(1920, 1920)):
        for event in events:
            frame = event.get("frame")
            if type(frame) is not int or not 0 <= frame < self.frames:
                raise ValueError(f"Action {event.get('id', 'unnamed')} lies outside the camera timeline")
            px, py = self.canvas_point((event["x"], event["y"]), frame)
            sx, sy, sw, sh = self.screen_rect(frame)
            cw, ch = canvas
            visible = (max(0.0, sx), max(0.0, sy),
                       min(float(cw), sx + sw), min(float(ch), sy + sh))
            if not (visible[0] - 1 <= px < visible[2] + 1 and visible[1] - 1 <= py < visible[3] + 1):
                raise ValueError(
                    f"Framing hides action {event.get('id', 'unnamed')} at "
                    f"({px:.1f}, {py:.1f}) on frame {frame}. Adjust the camera or the scene")
        return True
