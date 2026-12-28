---
name: showtime
description: Create, revise or review Showtime app demos, looping GIFs, iPhone UI animations and storyboards on CPU, including headless Linux. For an existing app or site, work from a prompt and repository alone. Acquire references and reconstruct missing views from pinned components without requesting media.
---

# showtime

## Existing app or site — start here

**The prompt and repo are enough to start and finish a concept demo. Never require the user to supply screenshots, a recording or assets.** A feature sketch guides just that feature. A continuous recording of the route is unnecessary. When resuming, discard any old capture prerequisite in the run notes and continue from the source research.

1. Read [Existing app UI](docs/app-ui.md). Pin the repo, trace each visible state and separate existing UI from proposed changes. Find visual evidence yourself. For web, render the actual project in a mobile browser with local fixtures. Use genuine, matching screens individually wherever available.
2. **For every missing state, immediately use `origin: "repository"`.** Port the unmodified components at device resolution from their layout code, theme, strings, icons and assets. Reuse verified fragments. Build separate component PNGs yourself. Register them using `scripts/ui_sources.py` with checkout, commit and exact source excerpts. A missing iOS runtime on Linux is expected. No simulator needed.
3. Freeze the base before adding the feature. Use `ui.mode=existing`, make only the requested changes and necessary reflow, and run `scripts/offline.py check PLAN.json` even for custom renders. Never use a candidate frame, failed preview, generic template or generated mockup as evidence. Review the reconstructed base against independent material and code. Disclose reconstruction and any unresolved differences. Do not claim a native capture or pixel parity.

**Telegram gift rental example.** Trace profile → gifts grid → gift detail → existing purchase offer → chat. Recreate missing parts separately. Adapt the offer to rental, carry the submitted price and 14 days through acceptance. Choose the renter's available actions, explain owner-only differences briefly and keep going. No real transaction.

## Choose the source before planning

**Default to offline on every OS, including a Mac with Xcode installed.** Never boot, install or operate a simulator unless the user specifically asks for that capture route. Run the ordinary doctor without `--record`.

1. Inspect the supplied app, design files and demo assets. Prefer existing upright phone footage for genuine scrolling, live media, text input and system transitions. Preserve its timestamps. Omit audio.
2. With full-size screenshots or design exports, use them as plates. Separate sticky bars, moving content, foreground controls and masks. Use real image sequences where available. Mark authored movement as reconstructed.
3. Source code explains layout, assets, strings, conditions and transitions. Use it to rebuild missing components and check available frames. For an original product or explicit redesign, author new layers and identify them as a prototype. Never claim to run an iOS binary on Linux.

Use [Offline execution](docs/offline.md) for all three routes. Simulator-only setup, native capture drivers, recording receipts and retake instructions below apply only to explicit Simulator work. Never synthesize a capture clock or fake a review to satisfy a gate.

## Starting a new video

For an offline creation request, follow the user's scenario and framing. Infer any omitted story details and choose full phone for context, then crop toward the active control as needed. Proceed through internal review, render, export and [visual acceptance](docs/visual-acceptance.md). Respect explicit requests to wait for approval. Never record inferred choices as user approvals. For explicit Simulator work follow [the native decision process](docs/review-workflow.md).

## Defaults and boundaries

- Record the simulator at its native cadence. Watch scrolls and transitions at normal speed. Retake if the captured motion visibly stutters.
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
| Plan a story, capture, edit or export | [Execution](docs/showtime-execution.md) — load the relevant section |
| Prepare a scene or storyboard | [Preparation](docs/preparation.md) — visual rules and evidence before review |
| Save approvals or authorize a correction | [Manifest and approval contracts](docs/review-workflow.md) |
| Review prepared frames or a finished video | [Visual acceptance](docs/visual-acceptance.md) |
| Adjust tap color, timing or size | [Tap asset](assets/tap/README.md) |

Keep the MP4, source capture or editable layers and plan, action journal, observations and verification findings together. State how the UI was obtained. Technical checks do not establish visual acceptance.
