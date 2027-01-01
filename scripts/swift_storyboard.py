"""Translate a pinned Interface Builder scene into a typed Swift object graph."""

import base64
import math
import re
import xml.etree.ElementTree as ET

TYPES = {
    "view": "UIView",
    "label": "UILabel",
    "imageView": "UIImageView",
    "button": "UIButton",
    "textField": "UITextField",
    "scrollView": "UIScrollView",
}


def identifier(value):
    if not re.fullmatch(r"[a-zA-Z_]\w*", value or "", re.ASCII):
        raise ValueError(f"Unsupported Interface Builder identifier {value!r}")
    return value


def literal(value):
    data = base64.b64encode(value.encode()).decode()
    return f'String(decoding: Data(base64Encoded: "{data}")!, as: UTF8.self)'


def number(value):
    v = float(value)
    if not math.isfinite(v) or abs(v) > 16384:
        raise ValueError("Invalid Interface Builder dimension")
    return v


def frame(element):
    rect = element.find("rect[@key='frame']")
    if rect is None:
        raise ValueError(f"Missing authored frame for {element.tag}")
    x, y, w, h = (number(rect.attrib[key]) for key in ("x", "y", "width", "height"))
    if w < 0 or h < 0:
        raise ValueError("Negative dimensions")
    return x, y, w, h


def scenes(source):
    if "<!DOCTYPE" in source or "<!ENTITY" in source:
        raise ValueError("Only self-contained storyboard documents are supported")
    document = ET.fromstring(source)
    for view in document.findall("./objects/view"):
        if view.get("customClass"):
            yield view, False
    for controller in document.findall("./scenes/scene/objects/viewController"):
        name = controller.get("customClass")
        if name:
            yield (
                controller,
                controller.get("id") == document.get("initialViewController"),
            )


class Scene:
    def __init__(self, controller, style, insets=None):
        self.controller = controller
        self.style = style
        self.assets = set()
        self.notes = set()
        self.nodes = {}
        self.actions = []
        is_view = controller.tag == "view"
        cls = identifier(controller.get("customClass"))
        self.lines = [
            f"let owner = {cls}(frame:win.bounds)"
            if is_view
            else f"let owner = {cls}()"
        ]
        root = controller if is_view else controller.find("view[@key='view']")
        if root is None:
            raise ValueError("Controller has no view in this storyboard")
        _, _, w, h = frame(root)
        if not (w.is_integer() and h.is_integer() and min(w, h) > 0):
            raise ValueError("Expected an integral storyboard viewport")
        self.viewport = (int(w), int(h))
        import ib_constraints
        self.constraint_ids = {}
        self.emit(root)
        self.rule_count = ib_constraints.compile_rules(self, root, insets)
        destinations = {**self.nodes, **self.constraint_ids}
        if not is_view:
            self.lines.append("owner.view = v0")
        for item in controller.findall("./connections/*"):
            if item.tag != "outlet" or item.get("destination") not in destinations:
                raise ValueError("Unresolved controller connection")
            prop = identifier(item.get("property"))
            self.lines.append(f"owner.{prop} = {destinations[item.get('destination')]}")
        self.lines += [f"v{i}.awakeFromNib()" for i in reversed(range(len(self.nodes)))]
        if is_view:
            self.notes.add(
                "XIB root instantiated with init(frame:). No archive decoder or external owner setup."
            )
            self.lines.append("win.addSubview(owner)")
        else:
            self.lines += ["owner.viewDidLoad()", "win.rootViewController = owner"]

    def color(self, item):
        if "white" in item.attrib:
            rgb = [number(item.get("white"))] * 3
        elif "red" in item.attrib:
            rgb = [number(item.attrib[k]) for k in ("red", "green", "blue")]
        else:
            token = item.get("systemColor") or item.get("cocoaTouchSystemColor")
            colors = {
                "blackColor": 0,
                "whiteColor": 0xFFFFFF,
                "clearColor": 0,
                "systemBackgroundColor": 0 if self.style == "dark" else 0xFFFFFF,
                "labelColor": 0xFFFFFF if self.style == "dark" else 0,
                "systemTealColor": 0x64D2FF if self.style == "dark" else 0x5AC8FA,
                "systemBlueColor": 0x0A84FF if self.style == "dark" else 0x007AFF,
            }
            if token not in colors:
                raise ValueError(f"Unresolved color {token}")
            if token == "clearColor":
                return "UIColor.clear"
            self.notes.add("System color mapped to portable palette: " + token)
            rgb = [((colors[token] >> n) & 255) / 255 for n in (16, 8, 0)]
        a = number(item.get("alpha", "1"))
        return f"UIColor(red:{rgb[0]}, green:{rgb[1]}, blue:{rgb[2]}, alpha:{a})"

    def emit(self, item, parent=None):
        tag = item.tag
        if tag not in TYPES or (
            item.get("customClass") and item is not self.controller
        ):
            raise ValueError(
                "Unsupported storyboard class: " + str(item.get("customClass", tag))
            )
        key = item.attrib["id"]
        if key in self.nodes:
            raise ValueError("Duplicate view id")
        var = f"v{len(self.nodes)}"
        self.nodes[key] = var
        x, y, w, h = frame(item)
        add = self.lines.append
        if item is self.controller:
            add(f"let {var} = owner")
        elif parent is None:
            add(f"let {var} = {TYPES[tag]}(frame:win.bounds)")
        else:
            add(
                f"let {var} = {TYPES[tag]}(frame: CGRect(x:{x}, y:{y}, width:{w}, height:{h}))"
            )
        if parent and item.get("translatesAutoresizingMaskIntoConstraints")=="NO" and item.get("fixedFrame")!="YES":
            add(f"{var}.translatesAutoresizingMaskIntoConstraints = false")
            for axis in ("horizontal","vertical"):
                for trait,method in [("Hugging","Hugging"),("CompressionResistance","CompressionResistance")]:
                    priority = item.get(axis+trait+"Priority")
                    if priority:
                        add(f"{var}.setContent{method}Priority(UILayoutPriority({number(priority)}), for:.{axis})")
        if parent:
            add(f"{parent}.addSubview({var})")
        for attr, prop in [
            ("hidden", "isHidden"),
            ("clipsSubviews", "clipsToBounds"),
            ("userInteractionEnabled", "isUserInteractionEnabled"),
        ]:
            if attr in item.attrib:
                add(f"{var}.{prop} = {'true' if item.get(attr) == 'YES' else 'false'}")
        if "alpha" in item.attrib:
            add(f"{var}.alpha = {number(item.get('alpha'))}")
        for color in item.findall("color"):
            prop = color.attrib["key"]
            if prop not in ("backgroundColor", "textColor", "tintColor"):
                raise ValueError("Unsupported color property " + prop)
            add(f"{var}.{prop} = {self.color(color)}")
        for attr in ("text", "placeholder"):
            if attr in item.attrib:
                add(f"{var}.{attr} = {literal(item.get(attr))}")
        if "textAlignment" in item.attrib:
            add(f"{var}.textAlignment = .{identifier(item.get('textAlignment'))}")
        font = item.find("fontDescription")
        if font is not None:
            size = number(font.attrib["pointSize"])
            target = var + ".titleLabel?" if tag == "button" else var
            weight = (
                "bold"
                if font.get("type") == "boldSystem"
                else identifier(font.get("weight", "regular"))
            )
            add(f"{target}.font = UIFont.systemFont(ofSize:{size}, weight:.{weight})")
            self.notes.add("Portable font substitution: " + font.get("name", "system"))
        if tag == "imageView":
            add(
                f"{var}.contentMode = .{identifier(item.get('contentMode', 'scaleToFill'))}"
            )
            if "image" in item.attrib:
                asset = item.get("image")
                self.assets.add(asset)
                add(f"{var}.image = UIImage(named:{literal(asset)})!")
        if tag == "button":
            for state in item.findall("state"):
                if state.get("key") != "normal" or state.get("image"):
                    raise ValueError("Unsupported button state")
                if "title" in state.attrib:
                    add(f"{var}.setTitle({literal(state.get('title'))}, for:.normal)")
                for color in state.findall("color[@key='titleColor']"):
                    add(f"{var}.setTitleColor({self.color(color)}, for:.normal)")
        for action in item.findall("./connections/*"):
            if action.tag == "outlet" and item is self.controller:
                continue
            if action.tag != "action" or action.get(
                "destination"
            ) != self.controller.get("id"):
                raise ValueError("Unsupported storyboard connection")
            selector = action.attrib["selector"]
            method = identifier(selector.removesuffix(":"))
            event = identifier(action.get("eventType"))
            args = "sender" if selector.endswith(":") else ""
            add(
                f"{var}.addAction(UIAction {{ [weak owner, weak {var}] _ in guard let sender = {var} else {{ return }}; owner?.{method}({args}) }}, for:.{event})"
            )
            self.actions.append(
                {
                    "selector": selector,
                    "event": event,
                    "view": key,
                    "frame": [x, y, w, h],
                }
            )
        for child in item.findall("./subviews/*"):
            self.emit(child, var)
