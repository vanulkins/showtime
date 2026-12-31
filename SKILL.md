---
name: showtime
description: Create, revise or review Showtime app demos, looping GIFs, iPhone UI animations and storyboards on CPU, including headless Linux. For a repository, implement the feature inside a private checkout and film the running project or its actual render tests. Use the active implementation and original assets from the pinned revision without requesting media.
---

# showtime

## Start with the unmodified screen

Before creating a scene, run the source checkout. On Linux with Swift, start with [automatic screen conversion](docs/app-ui.md#automatic-screen-conversion) using `python scripts/swift_convert.py CHECKOUT PLAN --cache CACHE`. It discovers classes in the project targets, resolves supported Storyboard and XIB scenes and generates a Swift driver. Match the requested state to screens.json yourself. Inspect spec.json, Mount.swift and the selected project code before execution. Drive the original actions with events. For programmatic roots also see [direct mount](docs/app-ui.md#direct-mount). The project owns the view hierarchy. When initialization needs dependencies, use the app's factory or test fixture in a minimal host. Keep geometry, subview creation, typography and rendering in the original implementation. A custom form assembled around a working control still counts as a mockup. A missing dependency is an engineering task. Continue with the compiler diagnostic and make a reproducible partial result available if necessary.

## Existing product? Build from this project

**Default for a repository, even when the prompt says only “concept”**. The concept is the requested change. Existing screens come from executing the shipping UI. Start with a working render of the real route. Build the change inside that target. Use [the capture commands](docs/app-ui.md#film-a-feature) from the checkout root to generate the production timeline. Establish renderer support before authoring any animation. Do not start a parallel UI renderer or use an earlier demo as a template.

1. Start a fresh run for this request. A feature in an existing product uses `ui.mode=existing`. Reuse another run only when the user explicitly asks to continue it. Installation samples are for smoke tests only. Never copy their content, scripts, screens or cast into a new project.
2. Read [Existing app UI](docs/app-ui.md). Fetch the requested commit or current default branch. Run `python scripts/project_scan.py CHECKOUT TERMS...` using the requested states and repository terminology. Follow the actual route from its entry point through feature flags, role, locale, theme and screen size. Inspect the active UI implementation, assets, fonts, strings and transitions. Paths are leads, never proof.
3. Build the unchanged states first. Use the actual project renderer, headless web build, component host or render tests. If automatic Swift conversion needs further dependencies, [resolve the target from its source](docs/app-ui.md#swift-on-cpu) with `swift_plan.py` and run the reviewed project code with `swift_cpu.py --modules --host` when compatible. For mixed projects [link the pinned Objective-C implementations](docs/app-ui.md#objective-c-on-linux) and advance the project callbacks with the host clock. For attributed text, custom drawing or in-process image assets, [enable CPU graphics](docs/app-ui.md#text-and-custom-drawing). Drive the real controls and preserve the original event callbacks. Distinguish partial components from full screens. Follow code and resolved resources from the same platform. Never search old screenshots, mockups or promotion videos for existing UI. Never require user media, a simulator, remote service or phone.
4. Choose content from the brief and current project. Follow its loaders, asset catalogs and authorized public data sources. When values are unspecified, select coherent fresh data appropriate to this scenario. Do not copy previous subjects, identifiers, language, collections, prices or outcomes. Keep selections consistent across the current sequence. Preserve explicitly requested data. Keep test content separate from UI structure.
5. Capture both commits using the same renderer and deterministic inputs. Keep `ui.require_app_frames=true`. Inspect the baseline and the feature diff. Film real intermediate states for motion. Use the resulting scene for both checks and export. Never substitute a second drawing script after verifying a component or geometry probe.
6. If blocked, try the project's own component host, render tests and an isolated harness calling the shipping components. Report the first unavailable dependency, affected states and what actually ran. Continue independent source work. Do not prompt the user to settle for a mockup, switch languages or connect hardware. Permission to reconstruct does not authorize redesign. Keep the existing route and controls. Only use approximation if independently requested in the brief, with a registered source for each screen. Never relabel a prerendered video as a redesign.
7. Review production states with the installed `scripts/offline.py check` and `frame`. Report both revisions, states, origin, substitutions and unresolved differences. Keep the plan and source evidence with editable projects. Timing and visual fidelity are separate findings.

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

Before production, run `scripts/showtime_doctor.py`; add `--record --axe <driver>` when recording. New runs use [the product profile](profiles/product.json); existing runs retain their configuration.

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
