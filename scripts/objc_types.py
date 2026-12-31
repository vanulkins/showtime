"""Import Objective-C value objects through real initializers and inheritance."""

from collections import defaultdict
import re

from objc_cpu import identifier
from objc_exports import SCALAR, split_type


def initializer(module, cls, method, types):
    name = method["name"]
    base, nullable = split_type(method["result"])
    if base != "instancetype" or (name != "init" and not name.startswith("initWith")):
        return None
    components = name.rstrip(":").split(":")
    label = components[0].removeprefix("initWith")
    if method["args"] and not label:
        return None
    components[0] = label[:1].lower() + label[1:]
    token = "st_" + module + "_" + cls + "_" + identifier(name.replace(":", "_"))
    args, decl, native, fields = [], [], [], []
    for i, typ in enumerate(method["args"]):
        kind, optional = split_type(typ)
        key = "arg" + str(i)
        if kind in SCALAR:
            c, swift = SCALAR[kind]
            decl.append(c + " " + key)
            fields.append(key)
            value = key
        elif kind.endswith(" *") and kind[:-2] in types:
            swift = kind[:-2] + ("?" if optional else "")
            decl.append("void *" + key)
            fields.append(key + ("?" if optional else "") + ".handle")
            value = f"(__bridge {kind}){key}"
        elif kind == "NSString *":
            swift = "String" + ("?" if optional else "")
            decl.append("const char *" + key)
            fields.append(key)
            value = f"({key} ? [NSString stringWithUTF8String:{key}] : nil)"
        elif re.fullmatch(r"NSDictionary\s*<NSString \*,\s*NSString \*> \*",kind):
            swift="[String:String]"+("?" if optional else "")
            decl.append("const char *"+key)
            encoded='String(decoding: try! JSONEncoder().encode('+('$0' if optional else key)+'),as:UTF8.self)'
            fields.append(key+'.map { '+encoded+' }' if optional else encoded)
            value=f"({key} ? [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:{key} length:strlen({key})] options:0 error:NULL] : nil)"
        elif kind=="NSRange":
            swift="NSRange"
            decl.extend([f"unsigned long {key}_start",f"unsigned long {key}_end"])
            fields.extend([f"UInt({key}.location)",f"UInt({key}.length)"])
            value=f"NSMakeRange({key}_start,{key}_end)"
        elif kind in ("CGPoint", "CGSize", "CGRect"):
            swift = kind
            parts = {
                "CGPoint": ["x", "y"],
                "CGSize": ["width", "height"],
                "CGRect": ["origin.x", "origin.y", "size.width", "size.height"],
            }[kind]
            values = []
            for j, part in enumerate(parts):
                item = key + "_" + str(j)
                decl.append("double " + item)
                fields.append(f"Double({key}.{part})")
                values.append(item)
            value = kind + "Make(" + ",".join(values) + ")"
        else:
            return None
        args.append(f"{identifier(components[i])} {key}:{swift}")
        native.append(name.split(":")[i] + ":" + value)
    declaration = f"void *{token}({', '.join(decl) or 'void'})"
    implementation = (
        declaration
        + " { @autoreleasepool { return (__bridge_retained void *)[["
        + cls
        + " alloc] "
        + (" ".join(native) if native else name)
        + "]; } }"
    )
    result = token + "(" + ", ".join(fields) + ")"
    body = (
        f"guard let p={result} else {{ return nil }}; self.init(retained:p)"
        if nullable
        else f"self.init(retained:{result})"
    )
    swift = (
        "public convenience init"
        + ("?" if nullable else "")
        + "("
        + ", ".join(args)
        + ") { "
        + body
        + " }"
    )
    return declaration + ";", implementation, swift


def generate(module, records):
    interfaces = {
        r["name"]: r["superclass"]
        for r in records
        if r["kind"] == 11 and r.get("superclass")
    }
    constructors = defaultdict(list)
    for r in records:
        if r["kind"] == 16 and "receiver" not in r and r["name"].startswith("init"):
            constructors[r["parent"]].append(r)
    types = {}
    for name in constructors:
        chain = []
        while name in interfaces and name not in chain:
            chain.append(name)
            name = interfaces[name]
        if name == "NSObject":
            for child in reversed(chain):
                types[identifier(child)] = interfaces[child]
    pieces = []
    names = []
    for cls, parent in types.items():
        bases = "STObject" if parent == "NSObject" else identifier(parent)
        methods = []
        for r in constructors.get(cls, []):
            code = initializer(module, cls, r, types)
            if code:
                methods.append(code)
                names.append(cls + "." + r["name"])
        # Convenience initializers retain the real instance. No replacement method bodies.
        header = "\n".join(h for h, _, _ in methods)
        impl = "\n".join(m for _, m, _ in methods)
        code = (
            f"public class {cls}:{bases} {{\n"
            + "\n".join(s for _, _, s in methods)
            + "\n}"
        )
        pieces.append((header, impl, code))
    return types, pieces, names
