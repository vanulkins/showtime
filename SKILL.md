---
name: showtime
description: Create, revise or review Showtime app demos, looping GIFs, iPhone UI animations and storyboards on CPU, including headless Linux. For named apps, require real screen references before drawing. Never invent existing UI from code alone.
---

# showtime

## First decision, before any mockup, code or storyboard

**Existing app + new feature = use the actual app screens.** A repository link, a feature sketch and a detailed prompt do **not** supply the original pixels. Never draw the surrounding app yourself. Never use your own output, a previous failed attempt, a generated replica, a UI kit, or an example of a new feature as the baseline.

1. For a named app, read [Existing app UI](docs/app-ui.md) first. Inspect the given repository and locate real, same-platform screenshots, captures, official screens or output from the actual app. Check each state. Preserve these as the screen layers. Change **only** the requested feature and its necessary reflow.
2. **If a real screen is missing, stop before drawing it.** Search the project and available authorized references first. Then ask in one message for the smallest missing set, usually one short screen recording. Continue research and timing work. Do not send invented previews. Never treat “make it beautiful” as permission to redesign. A user can explicitly request a separate free-design study.
3. Before any authored preview, register the originals with `scripts/ui_sources.py`. Use `ui.mode=existing`, run `scripts/offline.py check PLAN.json` even with a custom renderer, and compare every state with its original. No fallback to a different mode, custom painting or raw FFmpeg when checks fail. A video of drawn layers is still authored.

**Example — Telegram gift rental.** With only Telegram-iOS source and a mockup of the rental form, do not draw a profile, gift grid, gift detail or chat. Locate those original screens first. If unavailable, request one recording showing the profile → gifts → gift detail → existing offer UI → chat. Only the new rental controls and their state changes are design work.

## Choose the source before planning

**Default to offline on every OS, including a Mac with Xcode installed.** Never boot, install or operate a simulator unless the user specifically asks for that capture route. Run the ordinary doctor without `--record`.

1. Inspect the supplied app, design files and demo assets. Prefer existing upright phone footage for genuine scrolling, live media, text input and system transitions. Preserve its timestamps. Omit audio.
2. With full-size screenshots or design exports, use them as plates. Separate sticky bars, moving content, foreground controls and masks. Use real image sequences where available. Mark authored movement as reconstructed.
3. Source code explains layout, assets, strings, conditions and transitions. Use it alongside the original frames. For an original product or explicit redesign, author new layers and identify them as a prototype. Never claim to run an iOS binary on Linux.

Use [Offline execution](docs/offline.md) for all three routes. Simulator-only setup, native capture drivers, recording receipts and retake instructions below apply only to explicit Simulator work. Never synthesize a capture clock or fake a review to satisfy a gate.

## Starting a new video

1. Use the supplied scenario. Ask for it only if missing. For existing apps include the screen list, evidence and proposed changes in the plan.
2. Use the framing they already specified, including changes of framing during one video. If missing, ask which framing they want: top crop (`crop-top`), bottom crop (`crop-bottom`), or the whole phone (`full`). Wait for their choice before preparing the story for review.
3. Obtain approval of the scenario, composition and timing. Then prepare and internally review the actual scene, render or record, export and complete [Visual acceptance](docs/visual-acceptance.md) before sending the finished video. There is no separate user-facing preview or storyboard approval stage.

Ask one question at a time, in the conversation language. Treat information already supplied by the user as answered.

## Defaults and boundaries

- Record the simulator at its native cadence. Watch scrolls and transitions at normal speed. Retake if the captured motion visibly stutters.
- Let the approved scenario determine the length. Always produce a 1920×1920, constant-60-fps MP4 master with a readable result and a loop. Deliver MP4 by default. No editorial titles or captions; app text stays visible.
- For a requested GIF, use `scripts/showtime_gif.py export MASTER.mp4 OUTPUT.gif` and follow [mobile GIF checks](docs/visual-acceptance.md#mobile-gif). Keep 1920×1920 by default. Do not silently shrink for file size or deliver a preview as the final animation. Check the narrowest on-screen UI throughout a zoom. Inspect the actual GIF at phone size. Deliver the requested format and keep the master for future exports.
- Write the review copy of the user’s scenario, the saved scenario and on-screen content in English unless explicitly requested otherwise. Set `content.language` accordingly in both manifests. Explanations outside the scenario follow the user's conversation language.
- Scenario approval authorizes production within that story. Prepared materials still require internal review and evidence, not a second user decision. A direct correction request authorizes that scope; repeat affected checks before delivering the revised finished video. Never mark unseen materials as user-reviewed.
- The first video sent to the user must meet the same requirements as every later delivery: complete content, tap indicators, timing, framing and full technical and visual checks. Keep technical rehearsals internal. Fix failed checks before sending; if a required check cannot be completed, report the blocker rather than offering an unchecked preview for approval. Reuse a passing take or export; do not repeat it just to rename it “final”.
- Keep complete native transitions, scrolling and reading time. Trim idle waits.
- New videos use approved iPhone 17 or 18 family mockups and the bundled background palettes. Choose a matching phone model, color and background automatically; user preferences override these choices. Show the combination in the storyboard. See [Preparation](docs/preparation.md) for assets and capture matching.

- Apply the layout chosen by the user. Use `crop-top` for action near the top, `crop-bottom` for action near the composer, attachments or keyboard, and `full` to show the whole phone centered with 90 px above and below on a 1920 square. Use the selected framing in preparation, review and export.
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
