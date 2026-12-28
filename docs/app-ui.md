# Existing app UI

Use this workflow for a new feature in a real app, including a prompt that gives only a GitHub URL. Start with the unmodified app. Treat a design for the proposed feature as guidance for that change only. A bad past output is a negative example. Never use either as evidence for unrelated screens.

## Before drawing

1. List each distinct state, including the screen before the first tap, the destination of every navigation, sheets, keyboard, confirmation and final result. Camera zooms change framing only. Mark what already exists and exactly what the request adds or moves. Keep the same app version, platform, language, account role, appearance, scale and device throughout.
2. Open the supplied repository. Pin its revision. Follow the actual route from screen to child components, theme, strings, icon catalogs and animation files. Read layout calculations and state conditions. A README, a directory listing, one imported asset or the iPhone frame alone proves nothing about the UI. On a small server download just the relevant files. If GitHub CLI is unavailable, inspect the same pinned files with Git, the GitHub API or a local checkout. For example, with GitHub CLI, substitute the actual repository, branch and path and store results outside the skill.

```sh
repo=TelegramMessenger/Telegram-iOS
rev=$(gh api "repos/$repo/commits/master" --jq .sha)
gh api "repos/$repo/git/trees/$rev?recursive=1" > tree.json
# If truncated, query the relevant subtree separately.
path=submodules/TelegramUI/Components/Gifts/GiftViewScreen/Sources/GiftViewScreen.swift
gh api "repos/$repo/contents/$path?ref=$rev" -H 'Accept: application/vnd.github.raw+json' > GiftViewScreen.swift
```

3. Use genuine full-window frames of that state from the user, the app or official material when available. Preserve unchanged pixels, separate moving elements, and match the actual transitions. Prefer existing localized resources, type metrics, safe areas, artwork and animations. Use authorized assets. Do not invent substitute icons, emoji, gift illustrations, generic cards, gradients, glass, or new navigation for existing UI. Example scripts demonstrate rendering mechanics only.
4. Without a capture, first reconstruct the **unchanged** screen from the pinned implementation, measured layout, theme and real assets. Save that baseline before adding the feature. Trace every visible component, including server-supplied content. A source tree may lack runtime artwork, fonts or account-specific states. If a faithful baseline remains unsupported after looking for these, ask once for the missing screen, short recording or original asset. Continue supported work. Never silently substitute a freehand sketch, generated mockup, or another platform. Label reconstructions and unresolved differences honestly.
5. Apply only the feature changes on separate layers. Compare the prepared and encoded frames side by side with their references at the same scale. Hide the new layers. The original interface should remain, including the controls that move to make room. Compare intermediate frames for streaks, tears, doubled text and stationary bars sliding with the content. Reject inconsistent assets and altered unrelated UI even when pixel checks pass.

## Telegram iOS example

For a gift rental proposal, a sample of the new form describes only the proposed form. Search the checked-out revision for these components. Names and availability vary. Follow the actual active route.

| State | Inspect and preserve |
| --- | --- |
| Profile before and after scroll | ProfileHeaderLayout, PeerInfoHeaderNode, actions, ownership and tabs |
| Gifts pane | PeerInfoGiftsPaneNode, PeerInfoGiftsGridLayout and GiftItemComponent. Use real model, backdrop and pattern art. Check labels against each gift. |
| Selected gift | GiftViewScreen and its action components. Check which actions the viewer actually has. Insert only the requested action. |
| Offer | GiftOfferAlertController and related offer screens. Reuse the appropriate sheet, fields, selectors and price formatting. Adapt the supplied rental idea here. |
| Chat, pending and accepted | ChatMessageGiftOfferBubbleContentNode and the existing chat UI. Match the same user, gift, price and 14-day term through acceptance. |

Use the selected presentation theme and localized strings. Platform code can reference gift media from the server. If the matching art is unavailable, look for an authorized capture or asset before choosing a different real gift allowed by the brief. Never derive an entire profile from a rental form or give every grid item the selected gift's title. If a request conflicts with owner-only controls, identify the conflict and resolve the intended viewer state before changing unrelated UI.

## Evidence in the offline plan

Add `ui` at the top level of the plan. Each event names the visible screen it acts on with `"screen": "profile"` etc. Include stable frames for all screens, including results without taps. Use distinct names in time order. Frame indices refer to the unframed 60 Hz timeline. A screen may cover several actions while its preserved regions remain unchanged.

```json
{
  "ui": {
    "mode": "existing",
    "app": "Telegram iOS",
    "repository": "https://github.com/TelegramMessenger/Telegram-iOS",
    "revision": "4334a025cfdfcbf10ed5d98d5f07914797e7c19f",
    "screens": [{
      "name": "gift",
      "frame": 120,
      "origin": "screenshot",
      "provenance": "User capture of the selected gift before adding the new action",
      "reference": "references/gift.png",
      "sources": [{"file": "GiftViewScreen.swift", "symbol": "GiftViewScreen"}],
      "changes": "Insert the rental action and reflow its immediate neighbors",
      "preserve": [[12, 64, 378, 320], [16, 402, 370, 140]]
    }]
  }
}
```

Replace all example values with evidence for this take. Record the actual origin and original path or URL in `provenance`. Supply `repository`, `revision` and per-screen `sources` whenever a repository was supplied or used. Keep local snapshots of the inspected files. Paths resolve from the plan. Each symbol must occur in that source. Without a repo use actual screenshots, frames from recordings or official designs.

- `origin` is `screenshot`, `recording`, `design` (original product) or `reconstruction`. Use a full-screen still for `reference`. For reconstruction include the repo, source files, `measurements` explaining concrete geometry and typography, and `assets` listing local artwork or theme files. Never pass the candidate output off as its own baseline. Keep raw references, diff notes and source snapshots with the take.
- `preserve` lists unchanged rectangles in viewport points, before zoom. Cover distinct, recognizable parts of the existing UI, especially navigation, content and actions. Select stable areas with real detail. Use the same state and scroll position. Exclude only genuine changes, movement or dynamic data. Do not shrink boxes to hide mismatches.
- Run `python scripts/offline.py check PLAN.json` before rendering, including for custom cameras and pre-rendered screen videos. `frame` remains available to diagnose mismatches. Standard `render` repeats the check and writes `ui-check.json`. Check the final export separately. The comparison allows small codec differences. It cannot authenticate a reference, infer omitted states, verify the upstream commit or establish visual acceptance.
- Use `{"mode":"capture","origin":"actual recording source"}` only for an unmodified recording. A composed screen saved as MP4 is still authored. For a genuinely original product use `original`, or `redesign` only for an explicitly requested replacement of the existing design. In either case record the user's actual direction in `brief`. Adding a feature, “make it beautiful” and “improve this example” do not authorize a redesign. Older plans need the appropriate `ui` entry for check and render.
