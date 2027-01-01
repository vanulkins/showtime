# Offline execution

Use this route by default. It runs locally on the host that has the files. For a named app follow [Existing app UI](app-ui.md) first. A prompt specifies the change. The original product determines the existing screens. The CLI renders explicit timelines. There is no model download, UI automation, Apple runtime, network call or real-time screen recording.

## Workflow for the agent

1. Use [SKILL.md](../SKILL.md) defaults for unspecified choices. Start from the provided project or media. Find the shortest path from context through feature entry to action, readable result and loop. Identify what the app already renders. Document the planned source, composition, timing and any reconstructed elements with the story. Only use the approval workflow if requested.
2. Keep original captures, the checkout and unmodified components outside the run. Place the registered baselines, plan and feature layers in a new run directory. For an existing upright SDR phone capture, use `video`. Measure its viewport in app points and locate contacts from the actual UI. Confirm the model, dimensions, orientation, cadence and missing states. For VFR retain the real display times. For cuts use the reviewed observations and protected intervals in [the edit guide](showtime-execution.md#edit). Translate only the resulting tap and long-press events onto the edited clock. Do not invent interactions or insert a second ring over a recorded one.
3. For original products [Trails](../examples/trails/build.py) demonstrates layer mechanics. For existing products use [the project renderer](app-ui.md#film-a-feature) for the full route. The remaining drawing helpers are for original designs or explicitly requested approximations only. Read [phone_ui.py](../scripts/phone_ui.py) for point-based labels, paths, glass and a 402-point status bar. Import the helpers by adding the resolved skill's scripts directory to the generator's Python path. Use the project's licensed font or the included Inter. Respect the source viewport, safe areas, scale, texture and text metrics. The mockup already has an island. Never add duplicate hardware, status or keyboard layers.
4. Add [UI evidence](app-ui.md#evidence-in-the-offline-plan) to every plan, run `check`, then inspect source frames with `frame` for context, entry, action, result and transition interiors. Verify targets against the returned stage geometry. Retain the exact source, plan, timing notes and review evidence. Use the internal storyboard and delivery criteria in [visual-acceptance.md](visual-acceptance.md). A reconstruction requires the same motion and legibility checks and an explicit account of differences from reference. Native driver evidence applies only to actual native input. Never label an unreviewed output as approved.
5. Produce a new take. Inspect the decoded MP4, including every loop seam, tap contact, partial transition, clipping, keyboard and final reading interval. Report the source type, only completed checks and remaining uncertainty. Preserve the plan directory alongside the take. The snapshot in the take still resolves media relative to the original plan directory shown in `source.json`.

## Commands

For GIF delivery keep the verified MP4 and use [the mobile GIF exporter and checks](visual-acceptance.md#mobile-gif).

From the repository root with its Python environment active, choose writable paths outside the skill.

```sh
python scripts/showtime_doctor.py
python examples/trails/build.py ../trails
python scripts/offline.py check ../trails/scene.json
python scripts/offline.py frame ../trails/scene.json 84 ../transition.png
python scripts/offline.py render ../trails/scene.json ../take-01
python scripts/verify_screen.py ../trails/scene.json ../take-01/screen.mp4 --report ../take-01/rgb.json
python scripts/render_quality.py ../take-01/showtime.mp4 --render-report ../take-01/showtime.render.json --report ../take-01/check.json
```

The RGB comparison is optional for layered plans. It replays every frame of the authored screen before the final device composition, not the compressed delivery. Use the same rendering environment and input files. The example generator is optional. For an actual recording create this UTF-8 plan next to the file, replacing the example values with measured ones. The selected interval starts at frame zero.

```json
{
  "version": 1, "viewport": [402,874], "frames": 300,
  "layout": "full", "palette": "pastel", "device": "iphone-17-pro-silver",
  "video": "screen.mov",
  "ui": {"mode": "capture", "origin": "User-supplied unedited recording screen.mov"},
  "events": [{"id":"save","frame":72,"x":351,"y":88}]
}
```

For the two-screen example below, first [register the originals](app-ui.md#register-originals-first) as `list` and `item` from available frames or repository components for Example app. The second screen enters from the right and returns. Use screens with the same status bar. Adapt the transition to the actual product. If both screens include a status bar, clip the moving page below it.

```json
{
  "version": 1, "viewport": [402,874], "scale": 3, "frames": 300,
  "layout": "full", "palette": "sage", "device": "iphone-17-pro-silver",
  "ui": {"mode":"existing","app":"Example app","screens":[
    {"name":"list","frame":0,"origin":"user","reference":"ui-sources/list.png","changes":"Open item","preserve":[[0,60,402,360]]},
    {"name":"item","frame":134,"origin":"user","reference":"ui-sources/item.png","changes":"Return to list","preserve":[[0,60,402,360]]}
  ]},
  "layers": [
    {"image":"ui-sources/list.png","keys":[[0,0,0,402,874,1,0]]},
    {"image":"ui-sources/item.png","clip":[0,60,402,814],
     "keys":[[72,402,0,402,874,1,0,"decelerate"],[100,0,0,402,874,1,0],
             [251,0,0,402,874,1,0],[279,402,0,402,874,1,0]]}
  ],
  "events": [{"id":"open","screen":"list","frame":69,"x":90,"y":220},
             {"id":"back","screen":"item","frame":248,"x":38,"y":84}]
}
```

## Plan contract

- `frames` counts output ticks at 60 Hz. Do not assume a 30 fps recording contains 60 distinct samples. The renderer never synthesizes missing native movement. `viewport` describes the complete portrait window in points, before any crop. `scale` defaults to 3 pixels per point for authored screens. Use matching PNG dimensions for pixel preservation. Use standard sRGB artwork and SDR footage. Color-manage wide-gamut inputs first.
- Choose one [device ID](../assets/showtime/phones.json), one [palette ID](../assets/showtime/gradients.json) and `full`, `crop-top` or `crop-bottom`. The usual crop scale is 1. Check available memory before increasing `layout_scale`. The phone crops at the canvas boundary. The source remains complete.
- Choose exactly one of `video` and `layers`. Layers paint from back to front over `background` (default white). Use a static `image` or a `sequence` of PNG paths. `start` is inclusive, `end` exclusive, defaulting to the entire timeline. `every` ticks advance one image beginning at start and hold the last. Paths are relative to the plan. Use `clip:[x,y,width,height]` as a fixed viewing window for scrolling within a list or carousel.
- Each layer has ordered `keys`. Each key is `[frame,x,y,width,height,opacity,cornerRadius,curve?]` in absolute frame numbers and viewport points. Positions use the top left. Hold the first and last poses outside their key span. A key's curve governs the interval that follows. Choose `smooth` for symmetric movement, `decelerate` for an inertial tail, `settle` for damped overshoot, `linear` for measured samples and `step` for an instantaneous switch at the next key. Opacity runs from 0 to 1.
- `events` is required. Only `tap` (default) and `long_press` use the ring. Include an ID, contact `frame`, x and y. Holds include a positive integer `hold_frames` (up to 3600). Preserve the full 25-frame lead and release through contact + 15 for taps, plus hold_frames − 1 for holds. Optional `tint_rgb` is three integers. Use an empty list for a truly touch-free shot. A scroll is animated content, never a row of tap events.

### Camera track

Layered plans may add a `camera` list and `"loop"` options. A camera key is `{"frame", "focus":[x,y], "zoom", "curve"?}` in viewport points: the focus moves to the base screen centre and zoom (1 or more, interpolated in log space) scales the composed phone and screen. Supports `linear`, `step`, `smooth`, `decelerate` and `settle` like layer keys. Zoom is rejected when the requested screen rectangle needs more pixels than `viewport * scale`; render states at the required scale instead of enlarging a downscaled frame.

Camera plans render directly into the 1920 stage from the high-resolution states; no full-size lossless RGB master is written. Tap rings keep their planned canvas diameter and follow the camera-mapped target. `render` writes per-frame `camera.json` and `geometry` poses (`screen:[x,y,w,h]` in master pixels) for reports and GIF camera checks. With `"loop": true` (or `{"max_jump_ratio": 4}`) the render compares frame N-1 -> frame 0 with frame 0 -> frame 1 and fails on a repeated last frame or a jump.

```sh
python scripts/offline.py check examples/camera-track/scene.json
python scripts/offline.py render examples/camera-track/scene.json take-camera-01
```

## Motion recipes

- Start from about 72 settled frames for a simple control, 96 for a dense menu and 150 for a result. Extend to match reading needs. Include the anticipation of the next touch in this time. Delay the response a few frames after contact for a release-triggered action. Match recorded behavior when available.
- For a sheet, use a separate dim layer and rounded content on top. Animate the panel from the bottom in 30–42 frames. Keep the underlying app visible. For a shared image, remove the old copy before moving it, interpolate bounds and radius and animate labels and controls independently. Use a sequence for changing content. Keep fixed chrome outside moving content.
- For text, see [Reminders](../examples/reminders/build.py). Generate actual consecutive field states, one grapheme per PNG, with `every:2` for 30 characters/s. Avoid splitting compound emoji. Omit the caret during input and restore it in the final state. Do not animate the keyboard. Rebuild any unusable key feedback from source.
- To compare to a reference, align contact, release, first response and settled state separately. Inspect stationary frames at native scale and compare glyph baselines, safe areas and colors. Check moving edges and trajectories frame by frame. A technical pass cannot prove UIKit fidelity.

## Storage and reuse

The server streams individual frames, caches at most 96 MiB of decoded layer images and writes one lossless RGB screen master for authored scenes. Footage goes directly to the stage. Preserve space for the master, especially with moving textures. A single worker handles encoding. The final stage uses the original geometry, gradient, mask and contact mapping, resizes with Lanczos, blurs only under the animated ring and encodes H.264 at CRF 15. The local blur kernel and encoder settings differ from the original FFmpeg graph. Final H.264 is lossy.

If only presentation changes, keep the same source, events, model and layout. Edit a copy of the take's profile for the palette or color. Example for the authored take above:

```sh
python scripts/compose_pilot.py --config ../take-01/profile.json --work-dir ../take-01/stage render --server --capture ../take-01/screen.mp4 --events ../take-01/events.json --output ../take-01/revised.mp4 --crf 15
```

For footage point `--capture` to the input and keep the original duration limit. Each approved product export carries a render report and quality report. The low-level tools can also render test scenes with no human decision. They never issue a review receipt.