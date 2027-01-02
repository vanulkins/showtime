"""Import Objective-C value objects through real initializers and inheritance."""

from collections import defaultdict
import re

from objc_cpu import identifier
from objc_exports import SCALAR, split_type


def initializer(module, cls, method, types, enums):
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
    args, decl, fields, native, wraps = [], [], [], [], []
    for i, typ in enumerate(method["args"]):
        kind, optional = split_type(typ)
        key = "arg" + str(i)
        suffix = "?" if optional else ""
        if kind in SCALAR:
            c, swift_type = SCALAR[kind]
            decl.append(c + " " + key)
            fields.append(key)
            value = key
        elif kind in enums:
            if optional:
                return None
            c = enums[kind][0]
            swift_type = kind
            decl.append(c + " " + key)
            fields.append(key + ".rawValue")
            value = f"({kind}){key}"
        elif kind.endswith(" *") and kind[:-2] in types:
            swift_type = kind[:-2] + suffix
            decl.append("void *" + key)
            fields.append(key + ("?.handle" if optional else ".handle"))
            value = f"(__bridge {kind}){key}"
        elif kind == "NSString *":
            swift_type = "String" + suffix
            decl.append("const char *" + key)
            fields.append(key)
            value = f"({key} ? [NSString stringWithUTF8String:{key}] : nil)"
        elif re.fullmatch(r"NSDictionary\s*<NSString \*,\s*NSString \*> \*", kind):
            swift_type = "[String:String]" + suffix
            decl.append("const char *" + key)
            encoded = (
                "String(decoding: try! JSONEncoder().encode("
                + ("$0" if optional else key)
                + "),as:UTF8.self)"
            )
            fields.append(
                key + ".map { " + encoded + " }" if optional else encoded
            )
            value = (
                "("
                + key
                + " ? [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:"
                + key
                + " length:strlen("
                + key
                + ")] options:0 error:NULL] : nil)"
            )
        elif kind == "NSDictionary *":
            swift_type = "[AnyHashable:Any]" + suffix
            decl.append("const char *" + key + "_json")
            fields.append(f"stDictionaryJSON({key})")
            value = f"(__bridge_transfer NSDictionary *)st_json_dictionary({key}_json)"
        elif kind == "NSData *":
            swift_type = "Data" + suffix
            decl.extend(
                [
                    "const void *" + key + "_bytes",
                    "unsigned long " + key + "_length",
                ]
            )
            fields.extend([key + "_bytes", key + "_length"])
            value = f"[NSData dataWithBytes:{key}_bytes length:{key}_length]"
            wraps.append(("data", key))
        elif kind in ("uint8_t *", "const uint8_t *"):
            const = kind.startswith("const ")
            swift_type = (
                "UnsafePointer<UInt8>" if const else "UnsafeMutablePointer<UInt8>"
            ) + suffix
            decl.append(kind + key)
            fields.append(key)
            value = key
        elif kind == "NSRange":
            swift_type = "NSRange"
            decl.extend(
                [f"unsigned long {key}_start", f"unsigned long {key}_end"]
            )
            fields.extend([f"UInt({key}.location)", f"UInt({key}.length)"])
            value = f"NSMakeRange({key}_start, {key}_end)"
        elif kind in ("CGPoint", "CGSize", "CGRect"):
            swift_type = kind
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
        args.append(f"{identifier(components[i])} {key}:{swift_type}")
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
    call = token + "(" + ", ".join(fields) + ")"
    for wrap, key in reversed(wraps):
        if wrap == "data":
            call = (
                f"stWithData({key}) {{ {key}_bytes, {key}_length in return {call} }}"
            )
        else:
            call = f"stWithDictionary({key}) {{ {key}_ptr in return {call} }}"
    if nullable:
        body = f"let stResult = {call}\nguard let p = stResult else {{ return nil }}\nself.init(retained: p)"
    else:
        body = f"let stResult = {call}\nself.init(retained: stResult)"
    swift = (
        "public convenience init"
        + ("?" if nullable else "")
        + "("
        + ", ".join(args)
        + ") {\n"
        + body
        + "\n}"
    )
    return declaration + ";", implementation, swift


def generate(module, records, enums=None, references=None, required=()):
    interfaces = {
        r["name"]: r["superclass"]
        for r in records
        if r["kind"] == 11 and r.get("superclass")
    }
    constructors = defaultdict(list)
    for r in records:
        if r["kind"] == 16 and "receiver" not in r and r["name"].startswith("init"):
            constructors[r["parent"]].append(r)
    candidates = {}
    changed = True
    while changed:
        changed = False
        for name, parent in interfaces.items():
            if name in candidates:
                continue
            if parent == "NSObject" or parent in candidates:
                candidates[name] = parent
                changed = True
    if references is not None:
        selected = {
            name
            for name in candidates
            if name in references or name in required
        }
        def classes_in(value):
            base, _ = split_type(value)
            return {
                word
                for word in re.findall(r"[A-Za-z_]\w*", base)
                if word in candidates
            }
        changed = True
        while changed:
            changed = False
            for name in list(selected):
                parent = candidates.get(name)
                while parent in candidates:
                    if parent not in selected:
                        selected.add(parent)
                        changed = True
                    parent = candidates.get(parent)
                owner = name
                for record in records:
                    if record.get("receiver", record.get("parent")) != owner:
                        continue
                    if record["kind"] not in (14, 16, 17):
                        continue
                    dependencies = set()
                    for key in ("type", "result"):
                        if record.get(key):
                            dependencies |= classes_in(record[key])
                    for value in record.get("args", []):
                        dependencies |= classes_in(value)
                    for dependency in dependencies:
                        if dependency not in selected:
                            selected.add(dependency)
                            changed = True
        types = {
            identifier(name): candidates[name]
            for name in candidates
            if name in selected
        }
    else:
        types = {identifier(name): parent for name, parent in candidates.items()}
    pieces = []
    names = []
    for cls, parent in types.items():
        bases = "STObject" if parent == "NSObject" else identifier(parent)
        methods = []
        for r in constructors.get(cls, []):
            code = initializer(module, cls, r, types, enums or {})
            if code:
                methods.append(code)
                names.append(cls + "." + r["name"])
        header = "\n".join(h for h, _, _ in methods)
        impl = "\n".join(m for _, m, _ in methods)
        code = (
            f"public class {cls}:{bases} {{\n"
            + "\n".join(s for _, _, s in methods)
            + "\n}"
        )
        pieces.append((header, impl, code))
    return types, pieces, names