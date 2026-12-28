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
4. Use code for measurements and native behavior. It cannot certify a hand-drawn replica. If an authentic base is missing, look for original captures in the repository, supplied files and authorized first-party materials. Use the real target renderer when available and permitted. Without the required pixels, request a single short recording of the missing route. Do this before generating UI or previews. An explicit request for a separate redesign changes the scope. It must come from the user.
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

Use the selected presentation theme and localized strings. A single recording can supply all existing states. Do not ask the user to send a real offer or complete a transaction for reference material. Platform code can reference gift media from the server. If the matching art is unavailable, look for an authorized capture or asset before choosing a different real gift allowed by the brief. Never derive an entire profile from a rental form or give every grid item the selected gift's title. If a request conflicts with owner-only controls, identify the conflict and resolve the intended viewer state before changing unrelated UI.

Use one shared state for the chosen gift, its actual art, identifier, owner, price, unit, duration and recipient. Bind the submitted values to both chat cards. Compare the **last submitted** values with pending and accepted states, allowing legitimate changes while the form is being edited.

## Register originals first

Create an intake file from external inputs before drawing. Each id describes one stable state. Reuse an original for later states of the same view by listing it under separate ids. For example, two states can come from one recording.

```json
{
  "app": "Telegram iOS",
  "repository": "https://github.com/TelegramMessenger/Telegram-iOS",
  "revision": "4334a025cfdfcbf10ed5d98d5f07914797e7c19f",
  "screens": [
    {"name":"profile","file":"phone.mov","seconds":0.5,"origin":"user"},
    {"name":"gift","file":"phone.mov","seconds":5.2,"origin":"user"}
  ]
}
```

```sh
python scripts/ui_sources.py inputs/intake.json --run take
```

Use the actual pinned revision. Omit both repository fields only if no repository was supplied or used. Paths are relative to the intake. Keep originals outside the run. Omit `seconds` for screenshots. Allowed origins are `user` (their real capture), `official` (verified product frame) and `native` (actual app output). Keep the original URL or attachment identity in the run notes. Never reclassify example art as an original. The tool extracts full-resolution stills, stores hashes and creates `take/ui-sources/index.json` once. Include that index in scenario files so changes invalidate approval. Use a fresh run for different inputs.

## Evidence in the offline plan

Save the plan next to the ui-sources directory, e.g. `take/scene.json`. Add `ui` at the top level of the plan. Each event names the visible screen it acts on with `"screen": "profile"` etc. Include stable frames for all screens, including results without taps. Use distinct names in time order. Frame indices refer to the unframed 60 Hz timeline. A screen may cover several actions while its preserved regions remain unchanged. The excerpt below shows one entry. Include every registered state in the full plan.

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
      "origin": "user",
      "reference": "ui-sources/gift.png",
      "edits": [[8, 690, 386, 112]],
      "sources": [{"file": "GiftViewScreen.swift", "symbol": "GiftViewScreen"}],
      "changes": "Insert the rental action and reflow its immediate neighbors",
      "preserve": [[12, 64, 378, 320], [16, 402, 370, 140]]
    }]
  }
}
```

Use the registered images as the base layers. Each screen needs the same name, origin and reference as its entry in the index. For a repository, supply local copies of the sources implementing that state and the symbols you actually inspected. Paths resolve from the plan.

- `edits` is an optional list of rectangles in viewport points [x, y, width, height]. The default protects the whole screen. Specify only the new feature, necessary reflow and dynamic content. Use a real matching scroll position, keyboard state, sheet or message as the base. At least 40% of the screen must remain comparable. Where an entirely new feature fills most of the view, check a matching actual base state before the full-screen transition and review the new surface separately.
- `preserve` lists recognizable unchanged UI for additional comparison. Each sample and the frame just before each associated gesture are checked in local tiles outside the edits. Register separate stable states for a scroll, keyboard, or other changed background. Do not mask errors, shrink boxes or relax limits to pass.
- `python scripts/offline.py check take/scene.json`, `frame` and `render` use the same comparison. Keep the report with the take. For custom rendering run check on the actual unframed video before compositing. A technical pass cannot authenticate the original files, prove that all states were listed, read rendered text or establish visual acceptance. Compare outputs side by side, including the final values, contact frames and animation interiors.
- Use `{"mode":"capture","origin":"actual recording source"}` only for an unmodified recording. A composed screen saved as MP4 is still authored. For a genuinely original product use `original`, or `redesign` only for an explicitly requested replacement of the existing design. In either case record the user's actual direction in `brief`. Adding a feature, “make it beautiful” and “improve this example” do not authorize a redesign. Older plans need the appropriate `ui` entry for check and render.
