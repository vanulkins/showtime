"""Import fixed-layout C value records using Clang's field and size information."""

import re
from collections import defaultdict

from objc_exports import SCALAR

SWIFT = {key: pair[1] for key, pair in SCALAR.items() if key != "void"}
SWIFT.update(
    {
        name: name
        for name in (
            "CGSize",
            "CGPoint",
            "CGRect",
            "CGVector",
            "CGAffineTransform",
            "NSRange",
        )
    }
)
SWIFT.update(
    {
        "unsigned char": "UInt8",
        "signed char": "Int8",
        "uint8_t": "UInt8",
        "int8_t": "Int8",
        "uint16_t": "UInt16",
        "int16_t": "Int16",
        "unsigned short": "UInt16",
        "short": "Int16",
        "long long": "Int64",
        "unsigned long long": "UInt64",
        "unsigned long": "UInt",
    }
)
NAME = re.compile(r"[a-zA-Z_]\w*")


def field_type(tag, known):
    tag = tag.removeprefix("struct ")
    array = re.fullmatch(r"(.+?)\s*\[(\d+)\]", tag)
    if array:
        item = field_type(array[1], known)
        n = int(array[2])
        if not item or n < 2 or n > 64:
            return None
        return tuple("(" + ",".join([value] * n) + ")" for value in item)
    if tag in known:
        return tag, tag + "()"
    if tag in SWIFT:
        value = SWIFT[tag]
        default = (
            "false"
            if value == "Bool"
            else (
                value + "()"
                if value.startswith(
                    (
                        "CGPoint",
                        "CGSize",
                        "CGVector",
                        "CGRect",
                        "CGAffineTransform",
                        "NSRange",
                    )
                )
                else "0"
            )
        )
        return value, default
    return None


def generate(records):
    sizes = {}
    fields = defaultdict(list)
    for r in records:
        if r["kind"] == 2 and NAME.fullmatch(r["name"]) and r["size"] > 0:
            sizes[r["name"]] = r
        if r["kind"] == 6:
            fields[r["parent"]].append(r)
    types = {}
    layouts = {}
    while True:
        old = len(types)
        for name, layout in sizes.items():
            items = fields.get(name)
            if not items or name in types:
                continue
            if len({f["name"] for f in items}) != len(items):
                continue
            members = []
            args = []
            body = []
            offsets = []
            for item in items:
                f = item["name"]
                ft = field_type(item["type"], types)
                if (
                    item["bitField"]
                    or item["bitOffset"] < 0
                    or item["bitOffset"] % 8
                    or not NAME.fullmatch(f)
                    or not ft
                ):
                    break
                kind, default = ft
                members.append(f"public var `{f}`: {kind}")
                args.append(f"`{f}`: {kind} = {default}")
                body.append(f"self.`{f}` = `{f}`")
                offsets.append(
                    f"MemoryLayout<Self>.offset(of: \\Self.`{f}`) == {item['bitOffset'] // 8}"
                )
            else:
                checks = [
                    f"MemoryLayout<Self>.stride == {layout['size']}",
                    f"MemoryLayout<Self>.alignment == {layout['alignment']}",
                    *offsets,
                ]
                code = [
                    f"@frozen public struct {name} {{",
                    *members,
                    "public init(" + ", ".join(args) + ") {",
                    *body,
                    f'precondition({" && ".join(checks)}, "Unsupported C layout: {name}")',
                    "}",
                    "}",
                ]
                types[name] = "\n".join(code)
                layouts[name] = {
                    "size": layout["size"],
                    "alignment": layout["alignment"],
                    "fields": {f["name"]: f["bitOffset"] // 8 for f in items},
                }
        if len(types) == old:
            break
    return "\n".join(types.values()), layouts, sorted(sizes.keys() - types.keys())
