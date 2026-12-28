# Existing app UI

Use this workflow for a new feature in a real app, including a prompt that gives only a GitHub URL. Start with the unmodified app. Treat a design for the proposed feature as guidance for that change only. A bad past output is a negative example. Never use either as evidence for unrelated screens.

## Before drawing

**Never ask for media.** Inventory the entry, scroll positions, destinations, sheets, keyboard, confirmation and result. Keep one platform, revision, locale, theme, device and viewer role. Use the pinned implementation for every state. With a repository, never seek or inspect outside screenshots, marketing clips, blog demos or prior attempts for layout, pixels, icons, measuring or inspiration. A continuous route or a recording of a proposed feature is never required.

1. Pin the supplied repo. For a large project use a shallow partial clone and read selected blobs. Keep the checkout and your component generator outside the run, for example in `inputs/`.

```sh
cd inputs
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/TelegramMessenger/Telegram-iOS.git app
# On reuse, fetch the remote tip first. Avoid mixing a stale worktree and a new tree.
git -C app fetch --depth 1 origin HEAD
rev=$(git -C app rev-parse FETCH_HEAD)
git -C app rev-parse "$rev^{commit}"
git -C app ls-tree -r --name-only "$rev" | grep -E 'GiftViewScreen|StarsWithdrawalScreen|GiftOfferBubble'
git -C app show "$rev:submodules/TelegramUI/Components/Stars/StarsWithdrawalScreen/Sources/StarsWithdrawalScreen.swift" > offer.swift
cd ..
```

2. Trace the entry point, feature switches, user role and every child view. Read the actual layout, font, theme, localization, motion and asset selectors. Record the branch, default flags, computed frames and asset names. Extract catalog art directly from Git. Load runtime content such as an individual gift model from the app's legitimate data source. Never extract a finished UI element from a video or image.
3. Capture each reachable state with the same driver. Keep the report, original PNGs and route (strip session IDs and private data). The agent writes the route from the source or test selectors. No per-screen renderer belongs in the skill.

## Runtime capture

Run as an unprivileged user in an isolated test environment. Inspect project scripts before executing them. Use test data and authorized sessions only. Never submit production actions. For web install Playwright 1.49+ and its Chromium in the working directory or use `SHOWTIME_CHROME=chrome` for compatible system Chrome. Example with two real pages:

```sh
git clone --depth 1 https://github.com/mdn/pwa-examples.git mdn
python "$SHOWTIME/scripts/runtime_ui.py" mdn
cat >route.json <<EOF
{"target":"static","root":"cycletracker","app":"MDN","revision":"$(git -C mdn rev-parse HEAD)",
 "states":[{"name":"index","ready":"h1"},
 {"name":"detail","steps":[{"action":"tap","selector":"a[href^='javascript_functionality']"}],"ready":"#new-period"}]}
EOF
python "$SHOWTIME/scripts/runtime_ui.py" mdn route.json run
python "$SHOWTIME/scripts/offline.py" check run/scene.json
```

- `static` serves ordinary Git blobs directly from the pinned tree. Use `root` relative to the repo and optional `entry`. External dependencies are blocked. For a built web app run the project's own server from the checkout and use `"target":"web","url":"http://127.0.0.1:3000/"` instead. Use `engine` chromium or webkit. Each unique state needs a visible, specific ready selector. Steps support tap, wait and scroll with selector, or back. Do not inject CSS or JS.
- `ios` and `android` require a compatible build and an already authorized Appium session (XCUITest or UiAutomator2) on a test device, reachable via loopback, optionally via a secure tunnel. Set the actual package or bundle ID. Match viewport and scale to the screenshot, e.g. use pixels and scale 1. Use native selector objects for ready, tap and wait. Scroll takes `"points":[[180,620],[180,220]]` in driver coordinates. Example shape, replace all sample identifiers:

```json
{"target":"ios","app":"Example","revision":"FULL_SHA","package":"org.example.app",
 "endpoint":"http://127.0.0.1:4723","session":"SESSION_ID","viewport":[402,874],"scale":3,
 "states":[{"name":"details","steps":[{"action":"tap","selector":{"using":"accessibility id","value":"open"}}],
 "ready":{"using":"accessibility id","value":"details"}}]}
```

A Linux controller cannot run UIKit from Swift source. Never replace iOS with a web or Android build. Other frameworks need a supported execution target. Probe results do not imply build support. Only static capture reads the served files directly from Git. For other targets verify build provenance separately. An app ID or URL cannot prove its revision.

Capture writes a review plan holding each still for 60 ticks and a raw pixel check independent of phone geometry. This is not a finished animation. Phone export requires matching aspect. Retiming must keep layer intervals and screen frames aligned. Capture additional states for changes in existing UI. For proposed overlays specify minimal `edits` and keep `preserve` on stock controls outside them. The initial full-screen preserve wins over edits. All distinct poses are checked. Inspect the route and masks separately since hashes cannot authenticate an agent's intent. Missing transitions must be reported.

**Scope of the following legacy examples:** source ports and manual registry examples are only for explicitly authorized approximations (`offline.py render PLAN OUT --allow-reconstruction`) or separate asset diagnostics. Never use these as a fallback for an unavailable runtime.

## Telegram archives and animated gifts

For a current request check the remote revision first. Never switch to a stale tree for convenience. For Telegram iOS at `4334a025cfdfcbf10ed5d98d5f07914797e7c19f` the adapter also accepts an extracted source folder without Git. Pass the extracted root containing `submodules/` and an explicit `--revision 4334a025`. The loader checks every consumed file against Git blob IDs in `scripts/telegram_snapshot.json`. A missing, changed or unknown file requires the matching checkout. Other commits use Git. The archive index covers the sample route only.

For the optional offline example, run from the companion kit root. The kit includes a subset of source files, exact media, decoded frames and a three-state review project. Existing `review/scene.json` can be checked without network access or optional decoders. Install the UI dependencies to rebuild from the Swift sources.

```sh
python "$SHOWTIME/scripts/telegram_media.py" inputs/media DurovsCap-324 SwissWatch-728 PreciousPeach-1 HeartLocket-410 DiamondRing-110 SwissWatch-1 --cache media
python "$SHOWTIME/scripts/telegram_profile.py" Telegram-iOS inputs/media/gifts.json baseline --profile-style v2 --revision 4334a025 --gift 2 --exchange
python "$SHOWTIME/scripts/telegram_motion.py" inputs/media/gifts.json 2 take/watch
```

Use the cache before downloading. Only matching IDs can be reused. When an unspecified gift is unavailable choose another complete model. Preserve an explicitly requested identity. If access fails, keep working on other states and report the unsupported part before presenting a still as animation.

For an animated model read `watch/motion.json` under the plan folder. Put `motion="watch/motion.json"`, `collectible=manifest["identity"]`, `sequence=["watch/"+name for name in manifest["sequence"]]` and `every=manifest["every"]` on the layer. The renderer verifies hashes, order and cadence. Set its position using GiftCompositionComponent and hide the original model underneath. Reserve the full sequence duration. Retain the source TGS. A PNG sequence decoded frame by frame from TGS preserves motion. Scaling a single thumbnail does not.

## Telegram iOS example

Resolve the opening route first. Use **Profile v2** only for an explicitly enabled variant or a brief that specifies its circular actions with captions below. At `4334a025`, `SharedAccountContext.profileScreenRoute` → `ProfileV2Routing.opensProfileV2` requires the debug flag for an ordinary user and no server killswitch. Disclose that assumption. The ordinary default at this commit is `PeerInfoScreenImpl`. Trace the route again at the actual revision. Keep both implementations separate. A newer file alone cannot prove which UI ships.

To test the explicit v2 variant, build three **review frames** from the project directory after fetching `rev` above. Use a project venv. The sample assumes a saved contact opened outside a chat, voice and video enabled, notifications on, no visible phone, stories, gift collections or custom color. It uses fictional data, English strings and the day theme. Choose permitted public collectibles. The media command downloads models, patterns and color values only. Retry it to reuse completed downloads.

```sh
python -m pip install -r "$SHOWTIME/requirements.txt" -r "$SHOWTIME/requirements-ui.txt"
python "$SHOWTIME/scripts/telegram_media.py" inputs/media DurovsCap-324 SwissWatch-728 PreciousPeach-1 PlushPepe-1 HeartLocket-1 PlushPepe-12
python "$SHOWTIME/scripts/telegram_profile.py" inputs/app inputs/media/gifts.json baseline --revision "$rev" --profile-style v2 --gift 2
python "$SHOWTIME/scripts/offline.py" check baseline/scene.json
python "$SHOWTIME/scripts/offline.py" frame baseline/scene.json 0 baseline/checked.png
```

Inspect frames 0, 60 and 120 with `offline.py frame`. For an exchange example repeat the profile command with a fresh output directory and `--exchange`, then check and extract frame 120. Keep this three-still test out of the finished video. Reuse the registered components and animate the intervening states. For another opening profile, pass its screen with a telegram-grid part to `telegram_gift.states(repo, screen, zero_based_index)`. Adapt the sample contact name, avatar, locale and permissions in the port together.

Trace `GiftViewScreen.openMore` → reference source → `ContextSourceContainer` → `ContextControllerExtractedPresentationNode` → `ContextControllerActionsStackNode`. At 4334a025 actions have leading icons, title x=60 and a glass panel. The older ContextActionNode places icons on the other side. The example assumes a foreign peer allowing offers, no listing, theme, message or fiat value. Check each condition. Keep the owner avatar, shaded left column, primary-colored attributes and adjacent rarity pills from TableComponent. Keep model art, number and attributes from the same public record. Use a fresh media directory for older caches without details.

Never infer UI correctness from encoded frame counts, touch counts or a loop. Check the original rows before and after each insert, and inspect transition interiors for double text. If a sheet or menu is missing from the source-backed review, port it first. Report what you compared and any differences.

Inspect `checked.png` against the source before animating. `profile-layout.json` records frames in points, source blobs and assumptions. At 402 × 874 pt with three single-line rows the original Swift function at this commit gives a 120 pt avatar at (141, 76), five 54 pt circles at y=278 and a card at (16, 377). The selected Gifts pill and three miniatures follow the same list as the grid. A successful check only verifies preservation of the port.

For a different state, adapt the port from these selectors before registering the new baseline. A profile entered from chat swaps message for search. A stranger has extra action rows. A channel follows its own adapter. Keep collectible identity, number, art and attributes throughout. Do not send an actual offer.

| State | Active implementation and controls |
| --- | --- |
| Profile v2 | ProfileSnapshotAdapter → peerInfoHeaderButtons → ProfileHeaderLayout, ProfileActionButtonsView, ProfileContent, ProfileInfoCardView and ProfileScreenComponent. Verify the theme, contact actions, tab order and grid origin. |
| Classic profile | When explicitly targeting the default route at this commit, inspect PeerInfoHeaderNode and PeerInfoHeaderButtonNode. `telegram_ui.py --profile-style classic` probes only the action row. Port the full screen for this route before animating. |
| Gifts | Follow PeerInfoGiftsPaneNode → GiftsListView → PeerInfoGiftsGridLayout → GiftItemComponent. The adapter computes sizes from those files. Unlisted unique gifts show their serial number. Derive the selection lens, title and pane from one selected index. |
| Selected gift | Inspect GiftViewScreen.displaysHeaderButtons and the real offer action for the renter. Preserve the active presentation, rather than transplanting owner controls. |
| Sheet | Follow makeStarsWithdrawalScreen → StarsWithdrawalScreen.swift, case .starGiftOffer. Use its actual catalog lookups including Premium/Stars/StarLarge. GiftOfferAlertController confirms acceptance. Keep offer expiry distinct from the rental term. |
| Chat | Trace the chat header, composer and ChatMessageGiftOfferBubbleContentNode. Carry the submitted gift, amount, unit and 14-day term through pending and accepted states. |

Inter, glass, system chrome, gift patterns and gradients approximate native rendering. The fixture covers the initial contact profile only. Port the remaining screens and transitions from their actual components.

## Register originals first

The profile command calls `ui_sources.register` and writes `baseline/intake.json` with local checkout and media paths. Extend a copy with the other states, then register once in a new run.

```sh
python "$SHOWTIME/scripts/ui_sources.py" inputs/production.json --run take
```

Each repository state needs at least two visible parts, including actual Git art or an adapter. Use ordered parts with `kind`, exact `source` path at Git root, literal `match`, explanation in `use`, and pixel origin `at:[x,y]`. For example, an icon for the offer input uses the exact Swift binding.

```json
{"kind":"asset","at":[96,1500],"size":[72,72],
 "source":"submodules/TelegramUI/Components/Stars/StarsWithdrawalScreen/Sources/StarsWithdrawalScreen.swift",
 "match":"iconName = \"Premium/Stars/StarLarge\"","use":"Stars currency icon",
 "asset":"submodules/TelegramUI/Images.xcassets/Premium/Stars/StarLarge.imageset/StarLarge.pdf"}
```

- `asset` decodes the committed PDF, SVG, PNG, JPEG, WebP, TGS or Lottie JSON. Use `size` in pixels, optional `frame` (index or `"last"`) and template `tint`. Choose the correct scale and resolution for maximum zoom.
- `panel` uses pixel `size`, `fill` and optional `radius` in points. Bind the real point width, height or radius in the cited expression. `label` uses literal localized `text`, `color`, `pt` and optional Inter `weight`. Use `value` only for dynamic text bound to the code that displays it.
- Ports with additional component types belong in a project copy of the adapter. Keep the source mapping and tests. The tool checks excerpts, renders layers and stores evidence before animation. It cannot certify the meaning of arbitrary excerpts or translate a whole app automatically.
- Use `native` only for output from the actual project and `user` only for work explicitly based on supplied media. Give the input `file` relative to the intake and optional video `seconds`. Keep originals outside the run. `official` legacy stills are rejected on repository runs. Use a fresh run for different inputs.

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

Use the registered images as the base layers. Each screen needs the same name, origin and reference as its entry in the index. Repository parts already supply source evidence. For capture entries with a repo, add e.g. `"sources":[{"file":"PeerInfoHeaderNode.swift","symbol":"PeerInfoHeaderNode"}]` with the actual implementing files and symbols. Paths resolve from the plan.

- `edits` is an optional list of rectangles in viewport points [x, y, width, height]. The default protects the whole screen. Specify only the new feature, necessary reflow and dynamic content. Use a matching captured or source-derived scroll position, keyboard state, sheet or message as the base. At least 40% of the screen must remain comparable. Where an entirely new feature fills most of the view, check a matching base state before the full-screen transition and review the new surface separately.
- `preserve` lists recognizable unchanged UI for additional comparison. Each sample and the frame just before each associated gesture are checked in local tiles outside the edits. Register separate stable states for a scroll, keyboard, or other changed background. Do not mask errors, shrink boxes or relax limits to pass.
- `python scripts/offline.py check take/scene.json`, `frame` and `render` use the same comparison. Keep the report with the take. For custom rendering run check on the actual unframed video before compositing. A technical pass cannot authenticate the original files, prove that all states were listed, read rendered text or establish visual acceptance. Compare outputs side by side, including the final values, contact frames and animation interiors.
- Use `{"mode":"capture","origin":"actual recording source"}` only for an unmodified recording. A composed screen saved as MP4 is still authored. For a genuinely original product use `original`, or `redesign` only for an explicitly requested replacement of the existing design. In either case record the user's actual direction in `brief`. Adding a feature, “make it beautiful” and “improve this example” do not authorize a redesign. Older plans need the appropriate `ui` entry for check and render.
