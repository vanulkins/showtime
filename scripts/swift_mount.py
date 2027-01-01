"""Mount a shipping class directly. The input language only drives the responder chain."""

import base64
import re


def host(spec, mount, events=None, *, scene=None):
    kind, sep, name = mount.partition(":")
    if (
        not sep
        or kind not in ("controller", "view", "node", "swiftui")
        or not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", name, re.ASCII)
    ):
        raise ValueError("Expected controller:Type, view:Type, node:Type or swiftui:Type")
    module = spec["app"]
    if (
        not re.fullmatch(r"[A-Za-z_]\w*", module, re.ASCII)
        or module not in spec["libraries"]
    ):
        raise ValueError("Mount requires the planned entry library")
    if not spec.get("graphics"):
        raise ValueError("Mount requires a graphics plan")
    lines = ["import Foundation"]
    if kind == "swiftui":
        lines.append("import SwiftUI")
    if not spec.get("hostFile"):
        lines.append("@testable import " + module)
    lines += [
        "private func stRunProject() {",
        "let win = UIWindow(frame: UIScreen.main.bounds)",
        "win.makeKeyAndVisible()",
    ]
    if scene is not None:
        lines.extend(scene.lines)
    elif kind == "swiftui":
        lines.append(f"win.rootViewController = UIHostingController(rootView:{name}())")
    elif kind == "controller":
        lines.append(f"win.rootViewController = {name}()")
    elif kind == "view":
        lines.append(f"win.addSubview({name}(frame: win.bounds))")
    else:
        lines += [
            f"let root = {name}()",
            "root.frame = win.bounds",
            "win.addSubview(root.view)",
            "defer { withExtendedLifetime(root) {} }",
        ]
    lines.append("win.layoutIfNeeded()")
    if events is None:
        events = [["sample", "initial"]]
    if not isinstance(events, list) or len(events) > 2048:
        raise ValueError("Use a list of up to 2048 events")
    samples = set()
    touching = False
    frames = 0
    for step in events:
        if not isinstance(step, list) or not step:
            raise ValueError("Expected an event array")
        op, *args = step
        value = args[0] if len(args) == 1 else None
        if (
            op == "sample"
            and isinstance(value, str)
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", value)
            and value not in samples
        ):
            lines.append(f'stSample("{value}", win)')
            samples.add(value)
        elif op == "wait" and type(value) is int and 0 < value <= 3600:
            frames += value
            lines.append(
                f"for _ in 0..<{value} {{ STClock.advance(); win.layoutIfNeeded() }}"
            )
        elif (
            op in ("down", "move")
            and len(args) == 2
            and all(type(v) in (int, float) and abs(v) <= 16384 for v in args)
            and touching == (op == "move")
        ):
            call = "stBeginTouch" if op == "down" else "stMoveTouch"
            lines.append(f"win.{call}(CGPoint(x: {args[0]}, y: {args[1]}))")
            touching = True
        elif (
            op == "tap"
            and isinstance(value, str)
            and scene is not None
            and not touching
        ):
            matches = [a for a in scene.actions if value in (a["selector"], a["view"])]
            if len(matches) != 1:
                raise ValueError(f"Expected a single storyboard action for {value!r}")
            target = scene.nodes[matches[0]["view"]]
            lines.extend(
                [
                    "win.layoutIfNeeded()",
                    f"win.stBeginTouch({target}.convert(CGPoint(x:{target}.bounds.midX,y:{target}.bounds.midY),to:win))",
                    "STClock.advance()",
                    "win.stEndTouch()",
                ]
            )
            frames += 1
        elif op == "up" and not args and touching:
            lines.append("win.stEndTouch()")
            touching = False
        elif op == "type" and isinstance(value, str) and 0 < len(value) <= 4096:
            encoded = base64.b64encode(value.encode()).decode()
            var = f"input{len(lines)}"
            lines.append(
                f'guard let {var} = UIResponder.current as? UIKeyInput else {{ fatalError("No focused input") }}'
            )
            lines.append(
                f'{var}.insertText(String(decoding: Data(base64Encoded: "{encoded}")!, as: UTF8.self))'
            )
        else:
            raise ValueError(f"Invalid event or gesture sequence: {step!r}")
    if touching or not samples or len(samples) > 120 or frames > 3600:
        raise ValueError("Finish touches and capture 1–120 states within 3600 ticks")
    return "\n".join([*lines, "}", "stRunProject()", ""])
