---
name: showtime
description: Create, revise or review Showtime app demos, looping GIFs, iPhone UI animations and storyboards on CPU, including headless Linux. For a repository, prefer its actual headless renderer or project tests. Separate source approximations from app frames. Use the active implementation and original assets from the pinned revision without requesting media.
---

# showtime

## Repository provided? Start with the actual implementation

**Use code first, before drawing anything. Never search for or measure screenshots, blog demos, store artwork, old attempts or marketing videos, even for inspiration.** A user sketch guides only the requested change. No user media is needed. Ignore capture prerequisites and discard stale crops from earlier attempts when resuming.

1. Read [Existing app UI](docs/app-ui.md). Fetch the requested commit or current default branch. Verify the SHA and trace navigation, default flags, viewer state, theme, strings, geometry, animations and asset lookups. A downloaded repo and a matching symbol do not establish fidelity.
2. Run `python scripts/runtime_ui.py CHECKOUT` and follow [device-free rendering](docs/app-ui.md#device-free-rendering). Prefer executing the actual requested UI with local CPU software rendering. Use the same toolkit, source, flags, fonts, assets and viewer. A different platform or experimental fixture cannot establish the default UI. Never require a phone, simulator, remote service, recording or screenshots.
   For Swift on CPU try [source execution](docs/app-ui.md#swift-on-cpu) before reimplementing geometry. Use real layout functions and the portable view bridge for supported components. Never infer UIKit parity from a geometry test.
3. For an exact UI request set `ui.require_app_frames=true`. Keep the generated evidence. If no compatible local renderer can produce the requested state, identify that state and continue independent work. Do not invent it. For ordinary source reconstructions disclose approximations. Never patch the skill, replace its renderers, register a mock as native or use your own scene as the reference. Run the installed `scripts/offline.py check` in a separate process before previews or export. Use `frame` to inspect each state.
4. Only then add the new feature and necessary reflow. Check individual controls and transitions against the source, including hidden states and gesture frames. Report reconstructed elements, assumptions and unresolved differences. Do not claim UIKit parity.

### Recheck the requested app after installation or a scenario change

A working Trails render checks the installation only. Before animation, verify that the **production environment** can open the pinned UI sources and decode each required asset. For [Telegram Gifts with a ZIP or unavailable TGS](docs/app-ui.md#telegram-archives-and-animated-gifts), use the verified archive reader and local model cache. Separate existing screens from proposed controls. Never silently replace animation with a transformed catalog still or use a reference from another platform as iOS layout.

For delivery, distinguish frame count, taps and loop tests from the UI comparison. State the actual revision, route, screens compared and any substituted assets. Include the plan, registered originals, UI report and asset provenance with editable projects. Without evidence for a screen, describe its fidelity as unverified. A file count or attached source archive alone cannot establish that the video used it.

## Choose the source before planning

**Default to offline on all hosts.** Never install, boot or operate a simulator unless the user specifically requests Simulator capture. Run the ordinary doctor without `--record`. Do not issue fake capture or review receipts.

For work explicitly based on supplied footage or screenshots, preserve the original pixels and timestamps, separate fixed bars and moving elements, and identify authored motion. For original products or explicit redesigns identify the result as a prototype. See [Offline execution](docs/offline.md).

## Starting a new video

For an offline creation request, follow the user's scenario and framing. Infer any omitted story details and choose full phone for context, then crop toward the active control as needed. Proceed through internal review, render, export and [visual acceptance](docs/visual-acceptance.md). Respect explicit requests to wait for approval. Never record inferred choices as user approvals. For explicit Simulator work follow [the native decision process](docs/review-workflow.md).

## Defaults and boundaries

- For explicitly requested Simulator capture, record at the simulator’s native cadence. Watch scrolls and transitions at normal speed. Retake if the captured motion visibly stutters.
- Let the requested scenario determine the length. Always produce a 1920×1920, constant-60-fps MP4 master with a readable result and a loop. Deliver MP4 by default. No editorial titles or captions; app text stays visible.
- For a requested GIF, use `scripts/showtime_gif.py export MASTER.mp4 OUTPUT.gif` and follow [mobile GIF checks](docs/visual-acceptance.md#mobile-gif). Keep 1920×1920 by default. Do not silently shrink for file size or deliver a preview as the final animation. Check the narrowest on-screen UI throughout a zoom. Inspect the actual GIF at phone size. Deliver the requested format and keep the master for future exports.
- Write the review copy of the user’s scenario, the saved scenario and on-screen content in English unless explicitly requested otherwise. Set `content.language` accordingly in both manifests. Explanations outside the scenario follow the user's conversation language.
- Scenario approval authorizes production within that story. Prepared materials still require internal review and evidence, not a second user decision. A direct correction request authorizes that scope; repeat affected checks before delivering the revised finished video. Never mark unseen materials as user-reviewed.
- The first video sent to the user must meet the same requirements as every later delivery: complete content, tap indicators, timing, framing and full technical and visual checks. Keep technical rehearsals internal. Fix failed checks before sending; if a required check cannot be completed, report the blocker rather than offering an unchecked preview for approval. Reuse a passing take or export; do not repeat it just to rename it “final”.
- Keep complete native transitions, scrolling and reading time. Trim idle waits.
- New videos use approved iPhone 17 or 18 family mockups and the bundled background palettes. Choose a matching phone model, color and background automatically; user preferences override these choices. Show the combination in the storyboard. See [Preparation](docs/preparation.md) for assets and capture matching.

- Honor any specified framing. Use `crop-top` for action near the top, `crop-bottom` for action near the composer, attachments or keyboard, and `full` to show the whole phone centered with 90 px above and below on a 1920 square. Use the selected framing in preparation, review and export.
- Text appears character by character with the insertion caret hidden throughout typing. Restore the field's original caret appearance immediately after the final character or an interrupted input; do not add a pause for restoration. Keyboard keys must show no highlights, popup characters or tap indicators. [Standard typing driver](scripts/simulator/typing-driver.m) · [Usage](docs/showtime-execution.md#capture) · [Visual acceptance](docs/visual-acceptance.md)

Offline typing uses actual captured prefixes or independently rendered app-field layers, with the original keyboard fixed. Follow the same caret and gesture rules. Never describe a rendered field as native input.

## Workspace

This file's directory is the showtime root (`SHOWTIME`). Resolve it and invoke scripts by absolute path. Follow the target app's instructions. Read the relevant run's `run.json` and artifacts; update progress with `scripts/showtime_run.py init/note/status`. Progress is not approval.

Keep the installed skill and assets read-only during production. Write into the video's run directory; preserve previous takes and other agents' work. Use historical pilots only when supplied as references.

Before production, run `scripts/showtime_doctor.py`; add `--record --axe <driver>` when recording. New runs use [the product profile](profiles/telegram-product.json); existing runs retain their configuration.

## Read only what the task needs

| Task | Reference |
| --- | --- |
| Render a demo on CPU (default) | [Offline execution](docs/offline.md) |
| Plan a story, capture, edit or export | [Execution](docs/showtime-execution.md) — load the relevant section |
| Prepare a scene or storyboard | [Preparation](docs/preparation.md) — visual rules and evidence before review |
| Save approvals or authorize a correction | [Manifest and approval contracts](docs/review-workflow.md) |
| Review prepared frames or a finished video | [Visual acceptance](docs/visual-acceptance.md) |
| Adjust tap color, timing or size | [Tap asset](assets/tap/README.md) |

Keep the MP4, source capture or editable layers and plan, action journal, observations and verification findings together. State how the UI was obtained. Technical checks do not establish visual acceptance.
