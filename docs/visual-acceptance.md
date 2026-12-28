# Visual acceptance

## Storyboard review

During internal preparation, give a separate reviewer ordered app frames and the questions below, without the scenario, intended answers or reference videos. Use a fresh context (`fork_turns: "none"` where supported).

Ask what the frames show: context, feature entry, action, result, believable surroundings and continuity. The reviewer should identify ambiguous frames and distinguish observations from assumptions. Compare their answers with the intended story; fix unclear materials and repeat review. Record the actual answers using [the manifest contract](review-workflow.md#manifests). This is internal review; do not pause for user approval of the storyboard or a preview.

The author checks motion previews under [Preparation](preparation.md); still-frame comprehension does not establish animation quality.

## Existing app comparison

For a repository baseline first check each component against the active route, computed layout and actual catalog at the pinned revision. Compare dimensions, text, state conditions and artwork. Record inferred details and correct discrepancies before animation. A match against an authored baseline establishes continuity only.

After the blind story review, compare each screen with its [original UI evidence](app-ui.md) side by side. Check profile and scroll states, icons, fonts, colors, navigation, actual artwork and controls. Include intermediate frames and result states. Look for invented elements, repeated or mislabeled assets, clipping, horizontal corruption and broken blending. Record the reference, timestamp and intentional differences. Reject any unexplained change. A convincing story and a passing codec report do not prove app fidelity.

## Every delivered video

Apply this full checklist to the first video sent to the user and every revision. Watch the actual encoded export at normal speed and several uninterrupted loops; frame samples alone do not satisfy motion review. Check:

- The action visibly causes the promised benefit; context and entry are understandable without commentary.
- Names, avatars, dates, roles and scene state remain consistent. Text matches the manifest language and has sufficient unobstructed reading time.
- Reject any visible keypress highlight, popup letter or touch ring on keyboard keys while typing. Review the complete input interval in the exported video.
- The insertion caret stays hidden while characters appear and regains its original appearance immediately after the final character. Check the first character, the whole typing interval and the return; reject a flashing or lagging caret or an added pause for its restoration. A caret already hidden by the app may remain hidden. During rehearsal, also confirm restoration after interrupted input or focus loss.
- Full-viewport geometry, corners, visible controls, keyboard predictions, character typing and absence of editorial text still meet the preparation rules; unrelated tooltips and hints remain hidden throughout the flow.
- Scrolls and native navigation remain continuous across cuts. Inspect neighboring frames at suspicious jumps; 60-fps encoding alone proves nothing about source motion.
- Each tap and hold in the edited action sequence has a corresponding indicator in the render report and a visible ring at the correct target and time in the encoded video, with complete entry/release phases. Holds use contact timing, not command duration. Reject missing, extra or invisible indicators; an empty render-event list is valid only when the scene actually has no taps or holds. Never add rings to character typing.
- The approved framing, color and shadow remain correct. When changing backdrop blur, compare with/without frames: blur belongs under the ring, not its center or outside it.
- The loop follows a readable success state without implying its cancellation, freezing or truncating motion.

Run `render_quality.py` without `--cadence-only` for full decoding, duration, dimensions and frame cadence, the delivery format (silent H.264 4:2:0, square pixels, upright, starting at zero) and a blank or static picture; with `--render-report` it also fails when a tap ring does not show at its contact frame. It cannot tell whether a ring sits on the right control or whether the app animated smoothly. Save verification findings with the exact MP4 path and SHA-256, the technical report, the tap/event comparison and the results of the visual checks above. Technical checks do not establish visual acceptance.

Fix failed checks before delivery and repeat affected checks against the revised export. Mark unchecked properties `unverified` and capture defects `needs-new-capture`; neither is a passing delivery. If a required check cannot be completed, report the blocker instead of asking the user to approve an incomplete preview. Send the passing export as the finished video; reuse it unchanged when no correction is needed.

## Mobile GIF

Keep the original screenshot dimensions in the run. Prefer native-resolution inputs. Flag existing blur or insufficient detail early. Enlarging a screenshot cannot recover glyph edges that are already missing.

Export only from the verified 1920×1920 MP4. Use the actual screenshot before resizing for `--source` when working from a single full-screen reference. For multiple sources use the highest-resolution full screen. For ordinary renders the tool reads the matching `.render.json`. For animated cameras pass `--geometry camera.json` with `geometry` containing all frame geometries, including the full-phone opening and closing poses. Each geometry needs `screen: [x,y,width,height]` in master pixels.

```sh
python scripts/showtime_gif.py export take/showtime.mp4 take/showtime.gif
python scripts/showtime_gif.py check take/showtime.mp4 take/showtime.gif
```

The exporter defaults to 1920 px, converts from the master in two sequential passes, and checks the resulting GIF before publishing it. A smaller requested export can use `--edge` when the screen-detail check passes. The minimum edge is 1536 px. Increase it as needed to preserve the original UI pixel width at the narrowest visible screen, up to the detail available in the master. With unknown input width keep 1920. For a 759 px screen in the master and a 590 px screenshot, 900 px would leave 356 px of UI. At 1536 px the same shot retains 607 px. A higher-resolution source can require the full 1920.

Read the adjacent `.gif.json` and run `check` on any converted or optimized copy. Verify legibility of the smallest labels, strokes, icons and keyboard in both wide and close shots at a phone-sized viewing width. Watch motion, palette flicker, timing and the seam of the delivered file. Geometry and automatic decoding cannot establish visual sharpness. If an explicit upload limit conflicts with quality, explain the tradeoff before reducing detail. Keep a reduced review copy clearly separate from the final.
