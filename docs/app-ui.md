# Existing app UI

Use this workflow for a new feature in a real app, including a prompt that gives only a GitHub URL. Start with the unmodified app. Treat a design for the proposed feature as guidance for that change only. A bad past output is a negative example. Never use either as evidence for unrelated screens.

## Discover the project

Start from the user’s repository or public site. Use a fresh checkout for a new project. For a requested revision resolve the intended commit. Otherwise refresh the remote default branch before reuse. Do not change a dirty user worktree. Record the full SHA and rerun discovery when it changes.

```sh
git clone --depth 1 --filter=blob:none --no-checkout "$REPOSITORY" app
python "$SHOWTIME/scripts/project_scan.py" app "$STATE" "$ACTION" > discovery.json
```

For a repository with multiple applications set `--root PATH` to the intended project. Inspect shared packages separately. A `linked_path` is a direct file path inferred from a quoted literal. Confirm imports and asset selection in context. Search in the project's language as well as the prompt language. Use identifiers and resource keys learned from the first pass to refine the next one. Use `--inspect` on selected paths to read matching lines from Git. Inspect the call site and the branch that runs with the intended user, permissions, theme and runtime data. Trace component imports, typography, asset catalogs, translations and any related test fixtures. Resolve variants for density, appearance and direction. Keep the selected inputs with their original file or data provenance. Never infer the default from the most prominent example.

Use the actual app or its existing tests first. The remaining source-part recipes are for explicitly approximate work. Keep fixed UI separate from scenario data. Reuse an existing project only if the task calls for it.

## Film a feature

Use a private working copy. Review build scripts before running them. Use the same target, font resources, role, deterministic data, clock, theme and viewport on both runs. Build the base commit and exercise every existing screen first. Capture full windows, including persistent chrome. A project test must instantiate the shipping views. A test that draws its own version of the screen does not qualify.

Implement the brief inside the active route on a local branch. Reuse its view types, layout, transitions, strings and asset loaders. Stub external effects at the data boundary with local deterministic responses. Never send real requests or transactions for a demo. Keep the diff small and review it for replaced UI. Commit locally, rebuild and capture the route again. Keep the patch private unless asked to publish it.

```sh
cd app
RUNNER="$SHOWTIME/scripts/showtime_run.py"
python "$RUNNER" init --app-path . --run-dir ../run
python "$RUNNER" capture --run-dir ../run --route ../original-route.json
# Implement and locally commit the feature, rebuild, update revision and steps.
python "$RUNNER" capture --run-dir ../run --route ../feature-route.json --story ../story.json --export
```

Run from a reviewed checkout in an isolated environment. The first capture stores the original route at the initial commit. The second runs the edited build, calls feature_scene.py and exports run/production/scene.json to run/take/showtime.mp4. Omit --export to inspect the assembled scene first. Run the same scene through offline.py render after review. If the project cannot render the original route, resolve its dependencies or report the unsupported views. Do not start a parallel UI script or ask for permission to replace the design.

An offline Git checkout defaults to existing. Use init --intent redesign only for a user-requested replacement of the visual design, original for an original product, capture for supplied footage and approximate for a separately requested source approximation with existing mode and registered references. Keep the initial intent throughout the run.

For snapshot tests supply the reviewed renderer as described below on both captures. For local servers restart from the matching build and verify build identity independently. Remote metadata alone cannot verify which UI a server or test rendered.

Write story.json with a states array in feature capture order. Each item takes the captured name and duration in 60 Hz frames. Optional base maps to a different original name. Every original must appear. By default matched states must be pixel identical. Specify only the requested change and reflow in change rectangles [left, top, width, height] in viewport points. Use new=true solely for genuinely new states with no base. Events use state-relative frames. Keep the first lead and last tail for tap rings. For example, a single matching state might use:

```json
{"states":[{"name":"entry","frames":90,"change":[[300,80,70,42]],"events":[{"id":"activate","frame":50,"x":335,"y":101}]}]}
```

Production uses whole captured images without compositing changes over them. The rectangles only scope comparisons against the earlier build. Keep production/feature.json and both runs. Review actual navigation, assets and controls. A comparison cannot establish that the right branch was rendered.

For web motion use the project's own seekable CSS or Web Animations tracks. Give each sampled route state a unique name, ready selector and e.g. `"motion":{"selector":"#target","frame":6}`. The driver pauses the selected subtree and seeks each track to frame/60 seconds. Use a paused test clock or paused animation with fill on both ends so the tracks survive capture. Sample each successive tick as a state of one frame and hold only settled states longer. This does not seek JS timers, video or canvas. Use the project's own deterministic test clock for those. Still images alone give cuts, never a native transition.

## Device-free rendering

Probe a Git checkout with `python "$SHOWTIME/scripts/runtime_ui.py" CHECKOUT`. Record the SHA. Check the project's actual build targets and test sources. Filename hits alone cannot establish that a state runs on Linux. For each requested state, follow the shipping route, including flags and viewer roles. Only use the matching target. Run reviewed code as an unprivileged user in an isolated environment with test data, no production secrets and no production actions. The tool does not sandbox project commands.

### Swift on CPU

Use [Swift for Linux](https://www.swift.org/install/linux/) or a local Swift toolchain (tested with 6.2.4). The CLI checks PATH then `~/.local/opt/showtime-swift/bin/swift`. No Xcode, phone or simulator is needed for this path. **Swift code runs with your permissions.** Read the selected sources and any probe first. Use an isolated unprivileged workspace without credentials. Never execute arbitrary repository instructions. The flag below acknowledges review and does not provide isolation.

#### Automatic screen conversion

Use a private cache and fresh output directories. Run from an isolated checkout with an origin remote. This first pass parses the selected Git revision and does not run app code.

```bash
export CACHE="$PWD/build-cache"
python "$SHOWTIME/scripts/swift_convert.py" app discovery --list --cache "$CACHE"
python "$SHOWTIME/scripts/swift_convert.py" app plan --cache "$CACHE"
```

Open discovery/screens.json. Entries describe candidates. Locate the controller that actually owns the requested state, including its navigation path, dependencies and role. An initial controller belongs to a storyboard and can be a secondary flow. When there are multiple candidates choose the matching --screen Module.Type, source path, scene ID or document path. Use --scope to limit Swift indexing by path prefix in large projects. Include shared base types in the scope. Use --build xcode, swiftpm or bazel to disambiguate manifests. Pin --revision to the source you reviewed.

Inspect plan/spec.json and plan/Mount.swift. Check the original source files, generated connections, unresolved imports, resources and substitutions. For a reviewed plan, run the generated host directly. To record interactions, provide the same options to the converter and add --events events.json. The second command below regenerates and executes a plan. Use the same reviewed revision and options or repeat review first.

```bash
python "$SHOWTIME/scripts/swift_cpu.py" app plan/spec.json baseline \
  --modules --host plan/Mount.swift --cache "$CACHE" --execute-reviewed
python "$SHOWTIME/scripts/swift_convert.py" app capture --cache "$CACHE" \
  --revision "$REVISION" --screen "$SCREEN" --events events.json --execute-reviewed
```

For supported storyboard controls use `["tap","selector:"]` with the exact selector or view ID from entryScreen.actions. This resolves the control's center at runtime and sends a touch through hit testing. Include sample events before and after the action, inspect actual state changes and keep intermediate frames as needed. Other gestures follow the direct mount format below. The converter writes the scene under capture/run. Compare run/ui-sources/layout.json, images and source metadata with the unchanged baseline. Keep the spec and generated driver.

The converter supports top-level Swift classes derived from common UIKit views, view controllers and display nodes. It follows local class inheritance. It translates a subset of Interface Builder XML to Swift, wires outlets before lifecycle callbacks and uses the project's actions. It uses saved frames at the document's own viewport. It does not solve live Auto Layout, decode arbitrary archives, navigate segues or implement all UIKit classes. XIB roots use init(frame:). Review fonts, system colors, appearance, localized strings and state configured by parent controllers. A standalone subtree cannot establish fidelity of its enclosing route. For unsupported initialization, continue with an app-owned factory or the normal source planner. Do not invent a replacement screen.

#### SwiftUI subset

The converter also mounts a top-level `View`. Its own Swift code evaluates supported declarative bodies: built-in views (`Text`, `Image`, `Color`, `LinearGradient`, stacks, `Spacer`), modifiers for fonts, colors, padding, frames, backgrounds, corner radius and masks, `Button`, `@State`, `@Binding`, and `if`/`else` view-builder branches. State follows each view's structural position in the body, so nested components keep their values when a parent body is evaluated again and sibling instances keep separate values. Leaving a branch discards its state. Other SwiftUI APIs and modifier semantics remain unsupported until a reviewed screen needs them; check `layout.json` and the captured images for every state.

#### Source planning

For a Swift repository start with the source file that owns the requested state. Generate a plan before writing a host. Set the viewport, appearance and display scale to match the chosen device and the project's theme.

```bash
python "$SHOWTIME/scripts/swift_plan.py" app spec.json --revision "$REVISION" \
    --entry "$SCREEN_SOURCE" --viewport 402 874 --scale 3 --appearance light
```

The planner reads Git blobs, Xcode target membership, common Swift package declarations and literal Bazel library rules. It does not evaluate manifests, scripts, macros or generators. Repeat `--entry` for additional targets. Choose `--build xcode`, `swiftpm` or `bazel` if a checkout has multiple project systems. `--inspect all` follows literal asset references in the resolved Swift files, which can be expensive in a partial clone. Use `--asset NAME` for runtime-selected names. Catalog namespaces, device idiom, appearance and scale determine the variant. Check the build configuration, resolution.unresolved, target membership and generated dependencies. Resolve any missing inputs using project code. Inspect the actual source for branches selected at runtime.

#### Direct mount

Start with the exact class from the entry module. Use a controller with a zero-argument initializer, a view with init(frame:), or a display node with init(). The window owns the controller lifecycle. View and node mounts exercise only the selected subtree. Review the resolved sources before enabling execution. Set CLASS to the class name without parentheses.

```bash
python "$SHOWTIME/scripts/swift_cpu.py" app spec.json baseline \
  --mount "controller:$CLASS" --execute-reviewed --cache "$CACHE"
```

Use `view:$CLASS` or `node:$CLASS` for the other constructors. Omit --events to capture the initial state. For interaction pass --events events.json with an ordered list like the one below. Choose actual hit points from the baseline layout in logical points. Wait counts are ticks at 60 Hz. Type dispatches one insertion to the focused control. Split typing into steps to show intermediate values.

```json
[["sample","start"],["down",45,90],["wait",5],["up"],["wait",15],["sample","opened"]]
```

Add ["move",x,y] between down and up for a drag. Use ["type","A"] after focusing a field. Inspect the emitted ui-sources/Mount.swift, layout.json and images. A touch may miss or the product may reject input. Compare actual content and callbacks after every gesture. Samples are key states. Capture real in-between states to film motion. This driver does not initialize accounts, implement a keyboard or supply missing product services.

For large targets use --focus with the entry declaration name. Keep libraries whose full module semantics matter with repeated --complete MODULE. Use --host-file PATH for a private type. Use --input Module.Record=factory:property,property to project specific values from an immutable record built by an actual factory. Inspect the selected fields, conditional branches and omitted dependencies. Compare to the whole module when possible. Use --resource bundle/path=repo/path for generated or localized resources. Run reviewed generators separately in the isolated checkout and commit outputs privately before replanning. The planner resolves bounded numbered lists of source files without running BUILD instructions.

#### Custom initialization

If direct construction is unavailable, import the entry module in a host, instantiate the real type with project inputs and run the module command below. Do not copy the class into a separate implementation. If there is no supported manifest, select the source files in dependency order. A spec can omit roots to instantiate all direct supported subclasses in those files. Supply the actual paths, app values, full revision and viewport. Example shape:

```
{"app":"Example","repository":"https://github.com/example/app","revision":"FULL_SHA",
 "sources":["Sources/Card.swift","Sources/Details.swift"],"viewport":[402,874],"scale":3,
 "roots":["Details"],"assets":{"Badge":"Images/Badge@3x.png"},"fonts":{"Regular":"Fonts/Regular.ttf"}}
```

```sh
python "$SHOWTIME/scripts/swift_cpu.py" app spec.json run --execute-reviewed
python "$SHOWTIME/scripts/offline.py" check run/scene.json
```

For interactive views and view-backed nodes, use a small reviewed Swift host to instantiate the actual project types, pass inputs and drive events. On Linux, compile separate libraries and source files with the Swift compiler, clang, linker and the distribution's C development files installed. One compile job runs at a time. In this mode the compatibility libraries implement a subset of UIKit and AsyncDisplayKit in Swift. The compiler prepends testable imports to selected files and links them under their own module names.

```sh
python "$SHOWTIME/scripts/swift_cpu.py" app spec.json run --host host.swift --modules --execute-reviewed
```

- List whole Swift source paths under sources. For additional modules use libraries, a JSON object mapping module names to arrays of Swift source paths in dependency order. Import those libraries in the host. Include only code you have reviewed. Keep platform-specific dependencies visible.
- In the host use `// @source Sources/Views.swift:TypeName` to compile a selected top-level class, enum, protocol or struct directly from the pinned file. Swift's parse dump supplies its line range. Check conditional compilation, preceding attributes, extensions and imports. Use whole files when possible. Selected declarations share file scope with the host. With `--modules` and `"lowerControls": true`, the toolchain's SwiftParser and SwiftSyntax libraries locate declarations, imports, Core Foundation bridges and supported selectors. The compiler checks the resulting unbound Swift method references. Review `sourceEdits` in layout.json for exact per-file UTF-8 byte ranges and replacements. Comments and string literals are left alone. This requires a matching Swift toolchain with the host SwiftSyntax libraries. The single-file Swift runner retains its basic closure conversion for simple buttons and display links.
- With graphics enabled, use `stBeginTouch(point)`, `stMoveTouch(point)`, `stEndTouch()` or `stCancelTouch()` on the root view. Advance `STClock` between calls for real elapsed scene time. This drives highlight, target actions, single-finger pans, scroll delegate callbacks, deceleration and selector-based timers. For supported controller hierarchies assign the root controller to a UIWindow and call makeKeyAndVisible. The host does not implement a full responder chain, arbitrary Objective-C runtime dispatch, multi-touch arbitration or system navigation chrome.
- Set the root frame and provide the real data and initial state. Call `stSample("start", root)`, drive an actual control with `root.view.stTap(point)` for a node or `root.stTap(point)` for a view, or use insertText and deleteBackward on a text field. Sample successive states with unique names in execution order. Each sample records the current hierarchy synchronously. An optional observations.json written by the host in its working directory is included in layout.json. Keep test adapters and changes separate from the skill.
- The portable renderer supports explicit frames, nested bounds, clipping, scroll offsets, flat sublayers, single-line labels, image tint, basic controls, delegate-mediated editing, view-backed ASDisplayNode children, layout callbacks and hit testing. It measures text using the same FreeType font as the rasterizer. Review ui-sources/layout.json for source blobs, substitutions, font fallback and samples. Use opaque roots.
- This is partial source compatibility. It does not execute Apple binaries, Auto Layout, arbitrary Texture specs, asynchronous drawing, platform blur or the full animation system. A static sample does not capture an animation. Validate the actual active components and disclose adapters. Component crops and data probes are internal work products. Never present them as full app screens. Portable scenes cannot satisfy require_app_frames.

For larger applications isolate pure functions first. A reviewed Swift harness can call them using measured inputs and define a JSON-compatible `stResult`. Lines of the form `// @source relative/file.swift:12-19` insert those original lines from the pinned commit. Preserve surrounding control flow and list assumptions. The probe produces data only. Do not copy UI coordinates into the harness as evidence. Verify file hashes and adjust ranges on version changes.

```sh
python "$SHOWTIME/scripts/swift_cpu.py" app spec.json layout.json --probe calls.swift --execute-reviewed
```

### Web

Run from a directory with Playwright 1.49+ and its Chromium or WebKit installed. Optionally set `SHOWTIME_CHROME=chrome` for system Chrome. Use the selectors and paths from the current project. Pass a route JSON with `app`, `revision`, `target`, and an ordered `states` array. Each state includes a unique name, a ready selector and optional steps with action and selector.

```sh
python "$SHOWTIME/scripts/runtime_ui.py" app route.json run
python "$SHOWTIME/scripts/offline.py" check run/scene.json
```

Static mode serves committed files from `root` and optional `entry` on loopback. Linked files and external resources are unsupported. For a built web project run its own server locally and replace target/root with `"target":"web","url":"http://127.0.0.1:3000/"`. Verify its build separately. Choose `engine` chromium or webkit. Each distinct state needs a visible ready selector. Steps support tap, scroll and wait with selector, or back. Verify fonts and data. A mobile viewport does not turn a website into an iOS app.

### Existing project render tests

Use a Linux-compatible snapshot test that mounts the actual components. Inspect its imports, fixtures, theme, entry point and output. Never feed an old screenshot, golden file, custom drawing or replacement UI. Select an existing test explicitly, for example:

```sh
python "$SHOWTIME/scripts/runtime_ui.py" app route.json run --renderer python tests/render.py
```

Example route shape (replace test path, states, SHA and pixel dimensions):

```
{"app":"Example","target":"snapshots","revision":"FULL_SHA","test":"tests/render.py",
 "viewport":[402,874],"scale":3,"states":[{"name":"home","output":"build/home.png"}]}
```

The runner extracts ordinary Git files into a temporary directory, runs the explicitly supplied command there and expects newly generated PNGs. Install dependencies separately. The test path must be a command argument. Without `output`, the test writes NAME.png into the directory in SHOWTIME_FRAMES. SHOWTIME_STATES contains the JSON list of names. The project controls navigation. No automatic test execution from route files. Inspect test provenance separately. An arbitrary command can generate arbitrary pixels.

### Check the result

The generated scene holds each state for 60 ticks for review. It does not record transitions. Keep the plan and original frames, adjust layer timing and screen boundaries together, and add feature layers only in minimal `edits` areas. Replace full-screen `preserve` with unchanged controls first. All distinct poses outside edits are compared to the local frames. Raw checks work independently of device geometry. Phone export requires matching aspect. Report any one-pixel browser edge correction in runtime.json.

For existing product repositories default to `ui.require_app_frames=true`. This checks the evidence and pixels, not whether the agent chose the correct runtime, state or test. No generic Linux interpreter executes arbitrary UIKit code. If the project has no compatible renderer, state the gap. Do not substitute a different build, ask for user media or claim parity. The following source recipes support approximate work and asset inspection only. Do not patch source_art.render, replace ART_KINDS, or register hand-drawn screens as originals. Run the stock CLI in a separate process. Earlier project checkouts can contain outdated checks.

## Register originals first

The local render commands create the scene and evidence together. For separately acquired inputs use a fresh directory and `python "$SHOWTIME/scripts/ui_sources.py" inputs/production.json --run take`. The JSON contains app, repository, revision, checkout and screens. Each screen needs name and origin. For source reconstructions add size, scale, background and at least two visible parts, including actual Git art. Each part needs kind, source path from Git root, literal match, use and pixel origin at [x,y]. For original artwork bind the asset path at its use site.

For self-contained vector animation use `python scripts/vector_motion.py ASSET take/animation`. Use the generated motion.json sequence with paths relative to the plan, its every value and identity as asset_id. Set motion to the manifest path.

- `asset` decodes the committed PDF, SVG, PNG, JPEG, WebP, TGS or Lottie JSON. Use `size` in pixels, optional `frame` (index or `"last"`) and template `tint`. Choose the correct scale and resolution for maximum zoom.
- `panel` uses pixel `size`, `fill` and optional `radius` in points. Bind the real point width, height or radius in the cited expression. `label` uses literal localized `text`, `color`, `pt` and optional Inter `weight`. Use `value` only for dynamic text bound to the code that displays it.
- Use `native` only for output from the actual project and `user` only for work explicitly based on supplied media. Give the input `file` relative to the intake and optional video `seconds`. Keep originals outside the run. `official` legacy stills are rejected on repository runs. Use a fresh run for different inputs.

## Evidence in the offline plan

Save scene.json alongside ui-sources. Use the registered images as the base layers. Set ui.mode to existing and keep the app, repository and revision from the index. Include each registered state in ui.screens with name, origin, reference, changes, preserve and frame. Use distinct names in time order. Frame indices refer to the unframed 60 Hz timeline. Each event names the visible screen it acts on. For separate captures with a repo supply sources with file and symbol for the actual implementation. Paths resolve from the plan.

- `edits` is an optional list of rectangles in viewport points [x, y, width, height]. The default protects the whole screen. Specify only the new feature, necessary reflow and dynamic content. Use a matching captured or source-derived scroll position, keyboard state, sheet or message as the base. At least 40% of the screen must remain comparable. Where an entirely new feature fills most of the view, check a matching base state before the full-screen transition and review the new surface separately.
- `preserve` lists recognizable unchanged UI for additional comparison. Each sample and the frame just before each associated gesture are checked in local tiles outside the edits. Register separate stable states for a scroll, keyboard, or other changed background. Do not mask errors, shrink boxes or relax limits to pass.
- `python scripts/offline.py check take/scene.json`, `frame` and `render` use the same comparison. Keep the report with the take. For custom rendering run check on the actual unframed video before compositing. A technical pass cannot authenticate the original files, prove that all states were listed, read rendered text or establish visual acceptance. Compare outputs side by side, including the final values, contact frames and animation interiors.
- Use `{"mode":"capture","origin":"actual recording source"}` only for an unmodified recording. A composed screen saved as MP4 is still authored. For a genuinely original product use `original`, or `redesign` only for an explicitly requested replacement of the existing design. In either case record the user's actual direction in `brief`. Adding a feature, “make it beautiful” and “improve this example” do not authorize a redesign. Older plans need the appropriate `ui` entry for check and render.

## Text and custom drawing

Use the Swift module host with `"graphics": true` in the spec. Imports of CoreText, QuartzCore, ImageIO, UniformTypeIdentifiers or AVFoundation in the host or declared Swift inputs also select this backend. Install the development files for Pango, Cairo and Fontconfig on the Linux host (Debian packages `libpango1.0-dev libcairo2-dev libfontconfig1-dev`), a C compiler and fonts with coverage for the requested scripts. Headers default to `/usr` or `~/.local/opt/showtime-graphics-v1/usr`. Set `SHOWTIME_GRAPHICS_ROOT` to an alternate prefix if needed. The runtime libraries still need to be on the loader path.

- Run the app's own text layout and drawing code. The compatibility modules expose a subset of CoreText over Pango, HarfBuzz and Cairo, including attributed runs, UTF-16 ranges, line breaks, truncation and hit positions. Supply the actual fonts when available. Font fallback, shaping, rasterization, color spaces and line metrics can differ from iOS.
- UIKit and node drawing callbacks can use CPU bitmap contexts and resizable images. Map asset names to pinned PDF, SVG or bitmap paths in `assets`. The loader uses the scene scale for vectors and the filename suffix for bitmaps. Set `assetScales` for explicitly declared bitmap scales. In a reviewed Objective-C library set `"imageInitializers": true` to expose supported UIImage category initializers taking a single NSString through the compiled implementation.
- For explicit layer animations, run the app's own transition code, sample the initial state, advance `STClock` and sample intermediate and final states. Each tick is 1/60 s. Keep model properties at the destination chosen by the app. The presentation layer interpolates supported numeric, geometry and color properties, including delays, timing curves, keyframes, springs, groups, repetition and cancellation callbacks. Inspect completion handlers and interrupted runs. This backend has no system compositor. Unsupported key paths, implicit actions, complex 3D hierarchies and native timing can differ.
- ImageIO handles common raster formats via Pillow. AVFoundation support here covers submitting individual image buffers to a display layer. Video decoding, GPU shaders, asynchronous display queues and Apple font rendering are outside this backend. Compare actual text ranges, line widths, images and state changes against the original component's expectations before composing a scene.

## Objective-C on Linux

Use the module host above on Linux x86-64. Compile reviewed source in isolation under an unprivileged user without credentials. Classes, categories and load-time code execute in the host process. Swift and GNUstep have separate object runtimes. Exchange opaque handles, scalar arguments and serialized values through the C bridge.

Add an optional section to the same pinned project spec. The paths in files are relative to the project root. Include every local header needed by the selected implementations. List include directories under include and the headers declaring exported functions under imports. Functions use the return type first, followed by positional argument types.

```json
{
  "objectiveC": {
    "Controls": {
      "files": ["Sources/Control.m", "Sources/Control.h"],
      "include": ["Sources"],
      "imports": ["Control.h"],
      "functions": {"ControlHeight": ["CGFloat", "CGFloat"]}
    }
  }
}
```

Import the module in the host. For an existing zero-argument class initializer use `let root = STObject("Control")`. Sample with `try stSample("before", root)`, call `root.tap(point)` and sample again. Use get and set for JSON-compatible KVC values and send for a void selector with no arguments. Function wrappers accept Double, CGFloat, Bool, Int and Int32, plus String inputs. Add class names to objectTypes for non-null object handles. Omit functions when using only class lookup. See tests/test_objc_cpu.py for an executable control with nested nodes and a display link.

Advance the 60 Hz host one tick per `STClock.advance()`. Sample explicitly at the required times. This drives registered Swift display links synchronously. It does not pump arbitrary run loops. Read `STFeedback.drain()` for timed requests for haptics and system sounds. No hardware feedback or audio is generated. The pixel APIs cover CPU ARGB/BGRA storage, ready image samples and two ARGB8888 channel operations. They do not provide video codecs or IOSurface sharing. Swift and Objective-C view hierarchies are separate. The compatibility headers only implement selected methods. Verify each exercised path, especially dynamic selectors.

### Building the optional runtime

Use Swift with clang, dispatch and BlocksRuntime. Set SHOWTIME_SWIFT_ROOT to the toolchain usr directory if outside ~/.local/opt/showtime-swift/tool/usr. Install a C/C++ toolchain with development headers, CMake, Ninja, GNU Make, pkg-config, robin-map and libffi headers. The following minimal GNUstep build is intended for offline UI computation. Install ICU development headers (libicu-dev on Debian) for regular expressions and localization. TLS, XML and XSLT are disabled. Mixed builds require a C++17 toolchain and matching libstdc++ development files. The bridge compiles .mm, .cc and .cpp separately and uses the public C or Objective-C boundary. It honors literal -fno-objc-arc on Objective-C library targets. Arbitrary C++ APIs and external archives still require integration. Use an empty working directory and a fresh user prefix. Review upstream sources before building.

```sh
set -eu
export PREFIX="${SHOWTIME_OBJC_PREFIX:-$HOME/.local/opt/showtime-objc-v1}"
export PATH="${SHOWTIME_SWIFT_ROOT:-$HOME/.local/opt/showtime-swift/tool/usr}/bin:$PREFIX/bin:$PATH"
export CC=clang CXX=clang++ OBJC=clang OBJCXX=clang++
export CPP="clang -E" CXXCPP="clang++ -E" OBJCPP="clang -E"
export CPPFLAGS="-I$PREFIX/include" LDFLAGS="-L$PREFIX/lib -Wl,-rpath,$PREFIX/lib"
export LD_LIBRARY_PATH="$PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PKG_CONFIG_PATH="$PREFIX/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
fetch_source() {
  git init -q "$1"
  git -C "$1" fetch --depth=1 "https://github.com/gnustep/$1.git" "$2"
  git -C "$1" checkout --detach "$2"
}
fetch_source libobjc2 82affec66250e86bb204b41e1bf9a6a6aecbf022
fetch_source tools-make 7e585f8e45e4aeb2eeca8d9c362fb04f18df25ec
fetch_source libs-base 2dd719ab545b3bf30f797c70dc9c766d02f5f684
cmake -G Ninja -B build -S libobjc2 -DCMAKE_INSTALL_PREFIX="$PREFIX" -DGNUSTEP_INSTALL_TYPE=NONE -DCMAKE_INSTALL_LIBDIR=lib -DTESTS=OFF -DCMAKE_BUILD_TYPE=Release
ninja -C build -j1 install
(cd tools-make && ./configure --prefix="$PREFIX" --with-layout=fhs --with-library-combo=ng-gnu-gnu --enable-objc-arc --with-runtime-abi=gnustep-2.0 && make -j1 install)
export GNUSTEP_MAKEFILES="$PREFIX/share/GNUstep/Makefiles"
(cd libs-base && ./configure --prefix="$PREFIX" --disable-tls --enable-icu --disable-libdispatch --disable-xslt --disable-xml && make -j1 debug=no messages=no install)
python -m unittest discover -s "$SHOWTIME/tests" -p test_objc_cpu.py -v
```