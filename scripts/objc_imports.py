"""Import declared Swift instance members from C functions with swift_name.

For generated APIs, consider only names referenced by the Swift compilation.
The original object file and functions are still built and linked normally.
"""

import re
from pathlib import Path

from objc_cpu import identifier
from objc_exports import SCALAR, split_type


ATTRIBUTE = re.compile(
    rb'(?:__swift_name__|NS_SWIFT_NAME|swift_name)\s*\(\s*"?((?:getter:)?\w+\.\w+\(self:(?:\w+:)*\))"?\s*\)'
)


def extract(records, consumers):
    data = {}
    others = []
    imports = []
    skipped = 0
    for r in records:
        if r["kind"] != 8 or "offset" not in r:
            others.append(r)
            continue
        path = r["header"]
        if path not in data:
            data[path] = Path(path).read_bytes()
        source = data[path]
        start = r["offset"]
        end = source.find(b";", start, start + 4096)
        match = ATTRIBUTE.search(source, start, end if end != -1 else start)
        if not match:
            others.append(r)
            continue
        value = match[1].decode("ascii")
        owner, member = value.removeprefix("getter:").split(".", 1)
        name, args = member.split("(", 1)
        if consumers is not None and name not in consumers:
            skipped += 1
            continue
        imports.append(
            (r, owner, name, args[:-2].split(":")[1:], value.startswith("getter:"))
        )
    return others, imports, skipped


def wrapper(module, record, receiver, name, labels, getter, classes):
    native = identifier(record["name"])
    token = f"st_{module}_import_{native}"
    if (
        receiver not in classes
        or not record["args"]
        or split_type(record["args"][0])[0] != receiver + " *"
    ):
        return None
    if len(labels) != len(record["args"]) - 1 or (getter and labels):
        return None
    params = ["void *instance"]
    swift = []
    call = [f"(__bridge {receiver} *)instance"]
    args = ["handle"]
    for i, (label, kind) in enumerate(zip(labels, record["args"][1:])):
        var = f"a{i}"
        tag, optional = split_type(kind)
        if tag in SCALAR:
            c, ty = SCALAR[tag]
            value = var
            arg = var
        elif tag == "NSString *":
            c = "const char *"
            ty = "String" + ("?" if optional else "")
            value = f"({var} ? [NSString stringWithUTF8String:{var}] : nil)"
            arg = var
        elif tag.endswith(" *") and tag[:-2] in classes:
            c = "void *"
            ty = tag[:-2] + ("?" if optional else "")
            value = f"(__bridge {tag}){var}"
            arg = var + ("?" if optional else "") + ".handle"
        else:
            return None
        swift.append(f"{identifier(label)} {var}: {ty}")
        params.append(c + " " + var)
        call.append(value)
        args.append(arg)
    kind, nullable = split_type(record["result"])
    objc = f"{native}({', '.join(call)})"
    invoke = f"{token}({', '.join(args)})"
    if kind == "NSString *":
        c, ty = "char *", "String"
        impl = f"NSString *result = {objc}; return result ? strdup(result.UTF8String) : NULL;"
        fail = (
            "return nil"
            if nullable
            else 'preconditionFailure("Missing nonnull string")'
        )
        body = f"guard let p = {invoke} else {{ {fail} }}; defer {{ st_free(p) }}; return String(cString: p)"
    elif kind.endswith(" *") and kind[:-2] in classes:
        c, ty = "void *", kind[:-2]
        impl = f"return (__bridge_retained void *){objc};"
        if nullable:
            body = (
                f"guard let p = {invoke} else {{ return nil }}; return {ty}(retained:p)"
            )
        else:
            body = f"return {ty}(retained:{invoke})"
    elif kind in SCALAR:
        c, ty = SCALAR[kind]
        impl = f"return {objc};"
        body = f"return {invoke}"
    else:
        return None
    if nullable:
        ty += "?"
    proto = f"{c} {token}({', '.join(params)})"
    member = (
        f"var {identifier(name)}: {ty}"
        if getter
        else f"func {identifier(name)}({', '.join(swift)}) -> {ty}"
    )
    return (
        proto + ";",
        proto + " { @autoreleasepool { " + impl + " } }",
        f"public extension {receiver} {{ {member} {{ {body} }} }}",
    )


def generate(module, records, imports):
    classes = {
        r["parent"]
        for r in records
        if r["kind"] == 16 and "receiver" not in r and r["name"].startswith("init")
    }
    emitted = []
    unsupported = []
    pieces = []
    for entry in imports:
        code = wrapper(module, *entry, classes)
        name = entry[1] + "." + entry[2]
        if code:
            pieces.append(code)
            emitted.append(name)
        else:
            unsupported.append(name)
    return (
        "\n".join(h for h, _, _ in pieces),
        "\n".join(m for _, m, _ in pieces),
        "#if ST_GRAPHICS\n" + "\n".join(s for _, _, s in pieces) + "\n#endif",
        emitted,
        unsupported,
    )
