# Existing app UI

Use this workflow for a new feature in a real app, including a prompt that gives only a GitHub URL. Start with the unmodified app. Treat a design for the proposed feature as guidance for that change only. A bad past output is a negative example. Never use either as evidence for unrelated screens.

## Before drawing

**Never ask for media.** Inventory the entry, scroll positions, destinations, sheets, keyboard, confirmation and result. Keep one platform, revision, locale, theme, device and viewer role. Choose a baseline per state. Mix sources as needed. A continuous route or a recording of a proposed feature is never required.

1. Pin the supplied repo. For a large project use a shallow partial clone and read selected blobs. Keep the checkout and your component generator outside the run, for example in `inputs/`.

```sh
cd inputs
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/TelegramMessenger/Telegram-iOS.git app
rev=$(git -C app rev-parse HEAD)
git -C app ls-tree -r --name-only "$rev" | grep -E 'GiftViewScreen|StarsWithdrawalScreen|GiftOfferBubble'
git -C app show "$rev:submodules/TelegramUI/Components/Stars/StarsWithdrawalScreen/Sources/StarsWithdrawalScreen.swift" > offer.swift
cd ..
```

2. Follow the active route to layout calculations, conditional actions, theme, localized strings, icon catalogs and animation files. Use the actual renderer where available. Search project snapshots, tests and first-party materials yourself. A matching full view can be registered directly. Use partial frames for their verified regions only. Do not stretch a marketing composition to fill a screen.
3. For each missing view port its existing components following [the source recipe](#register-originals-first). Use real assets and typography where licensed. Translate point dimensions, clipping, type metrics, safe areas, scroll offsets and motion constants. Separate fixed bars, moving content and overlays. Use `scripts/phone_ui.py`, vector renders or HTML/CSS for this translation. No example layouts, generic cards, AI illustrations, emoji replacements or inferred extra navigation. Check every port against the pinned source **before** it becomes a baseline. List the computed and rendered bounds of key controls, text sizes and actual assets side by side. Correct mismatches. Compare against independent examples where available and record any inferred details. If a private resource is unavailable, choose an accessible equivalent state within the brief and report the limitation.
4. Freeze these views, then add only the requested feature and necessary reflow. Hide feature layers to check the original base. Review intermediate frames for clipping, duplicated text and sliding chrome. Keep checks even when the operating system cannot run the target binary.

## Websites

Use the real project with safe local fixtures or an authorized public route. Render in an isolated browser. Inspect project scripts before running them. Avoid production submissions. With Playwright or playwright-core available in the project and Chromium installed, run from that project (set `SHOWTIME_CHROME=chrome` for system Chrome).

```sh
node "$SHOWTIME/scripts/web_capture.cjs" http://127.0.0.1:3000/ '[data-ready]' "$PWD/list.png"
```

Replace the selector with visible loaded content. If the agent host bundles Playwright, set `NODE_PATH` to its node_modules directory for this command. The helper uses a 402×874 mobile viewport at 3×. For other states import its `capture(page, selector, output)` after navigating with Playwright, or use existing browser tools. Verify fonts, responsive layout and loaded media. Register an actual page as `native` and note browser and URL. If the project cannot run, use its component, style and asset files with the repository recipe.

## Telegram iOS example

For a gift rental proposal, a sample of the new form describes only the proposed form. Search the checked-out revision for these components. Names and availability vary. Follow the actual active route.

| State | Inspect and preserve |
| --- | --- |
| Profile before and after scroll | ProfileHeaderLayout, PeerInfoHeaderNode, actions, ownership and tabs |
| Gifts pane | PeerInfoGiftsPaneNode, PeerInfoGiftsGridLayout and GiftItemComponent. Use real model, backdrop and pattern art. Check labels against each gift. |
| Selected gift | GiftViewScreen and its action components. Check which actions the viewer actually has. Insert only the requested action. |
| Offer | Follow GiftViewScreen → makeStarsWithdrawalScreen → StarsWithdrawalScreen.swift, case .starGiftOffer. GiftOfferAlertController is the **acceptance confirmation**. Reuse the appropriate sheet, fields, selectors and price formatting. Adapt the supplied rental idea here. |
| Chat, pending and accepted | ChatMessageGiftOfferBubbleContentNode and the existing chat UI. Match the same user, gift, price and 14-day term through acceptance. |

Use the selected presentation theme and localized strings. Do not ask the user to send a real offer or complete a transaction for reference material. Platform code can reference gift media from the server. Look for actual model media in public collectible previews, official clips or bundled demos. Choose another verifiable real gift if the brief allows. Never derive an entire profile from a rental form or give every grid item the selected gift's title. For a renter, use the actions available on another person’s gift. Insert Rent beside the relevant offer action. Explain the ownership choice and proceed. Offer validity and rental length are distinct. Implement the 14-day term as a new control if needed.

Use one shared state for the chosen gift, its actual art, identifier, owner, price, unit, duration and recipient. Bind the submitted values to both chat cards. Compare the **last submitted** values with pending and accepted states, allowing legitimate changes while the form is being edited.

## Register originals first

For `repository`, **you generate the parts**, without user media. Write an independent pre-feature generator. Read the actual commit, resolve expressions for the chosen device, and render each component to a tightly bounded PNG at final resolution. Bind each to an exact, case-sensitive source fragment and explain what you used. Record measurements, asset origins and unavoidable substitutions in the generator. Save this generator and the parts with the project. Do not split a completed screenshot into parts or include proposed UI.

Example intake for `inputs/intake.json` showing two component bindings. Complete the other components (including the underlying screen) and states before production. Replace the revision and matches with your checkout's values. Here coordinates and sizes are **pixels** at 3×. Each part is placed at its natural size, in order.

```json
{
  "app": "Telegram iOS",
  "repository": "https://github.com/TelegramMessenger/Telegram-iOS",
  "checkout": "app",
  "revision": "4334a025cfdfcbf10ed5d98d5f07914797e7c19f",
  "screens": [{
    "name": "offer", "origin": "repository",
    "size": [1206,2622], "background": "#efeff4",
    "parts": [
      {"file":"title.png","at":[0,1110],
       "source":"submodules/TelegramUI/Components/Stars/StarsWithdrawalScreen/Sources/StarsWithdrawalScreen.swift",
       "match":"Text(text: titleString, font: Font.bold(17.0)",
       "use":"Centered sheet title, 17 pt bold, Gift.Offer.Title in the selected locale"},
      {"file":"currency.png","at":[48,1272],
       "source":"submodules/TelegramUI/Components/Stars/StarsWithdrawalScreen/Sources/StarsWithdrawalScreen.swift",
       "match":"let sideInset: CGFloat = 16.0",
       "use":"Render the Stars and GRAM selector with 16 pt insets on both sides"}
    ]
  }]
}
```

```sh
python "$SHOWTIME/scripts/ui_sources.py" inputs/intake.json --run take
```

Use at least two visible components per repository state. Paths are relative to the intake except `source`, relative to the Git root. Registration reads committed blobs, checks the excerpts, composes the baseline and saves component evidence with hashes. It does not execute the app or translate Swift automatically.

For a matching capture use a screen such as `{"name":"profile","origin":"official","file":"demo.mp4","seconds":0.5}`. Omit `seconds` for an image. Other capture origins are `native` (actual app output) and `user` (already supplied real frame). Keep originals outside the run, note their provenance and omit repo fields only when no repo was used. The tool creates `take/ui-sources/index.json` once. Include it in scenario files. Use a fresh run for different inputs.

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
      "name": "offer",
      "frame": 120,
      "origin": "repository",
      "reference": "ui-sources/offer.png",
      "edits": [[8, 690, 386, 112]],
      "changes": "Add the rental term row",
      "preserve": [[12, 64, 378, 320], [16, 402, 370, 140]]
    }]
  }
}
```

Use the registered images as the base layers. Each screen needs the same name, origin and reference as its entry in the index. Repository parts already supply source evidence. For capture entries with a repo, add e.g. `"sources":[{"file":"ProfileHeaderLayout.swift","symbol":"ProfileHeaderLayout"}]` with the actual implementing files and symbols. Paths resolve from the plan.

- `edits` is an optional list of rectangles in viewport points [x, y, width, height]. The default protects the whole screen. Specify only the new feature, necessary reflow and dynamic content. Use a matching captured or source-derived scroll position, keyboard state, sheet or message as the base. At least 40% of the screen must remain comparable. Where an entirely new feature fills most of the view, check a matching base state before the full-screen transition and review the new surface separately.
- `preserve` lists recognizable unchanged UI for additional comparison. Each sample and the frame just before each associated gesture are checked in local tiles outside the edits. Register separate stable states for a scroll, keyboard, or other changed background. Do not mask errors, shrink boxes or relax limits to pass.
- `python scripts/offline.py check take/scene.json`, `frame` and `render` use the same comparison. Keep the report with the take. For custom rendering run check on the actual unframed video before compositing. A technical pass cannot authenticate the original files, prove that all states were listed, read rendered text or establish visual acceptance. Compare outputs side by side, including the final values, contact frames and animation interiors.
- Use `{"mode":"capture","origin":"actual recording source"}` only for an unmodified recording. A composed screen saved as MP4 is still authored. For a genuinely original product use `original`, or `redesign` only for an explicitly requested replacement of the existing design. In either case record the user's actual direction in `brief`. Adding a feature, “make it beautiful” and “improve this example” do not authorize a redesign. Older plans need the appropriate `ui` entry for check and render.
