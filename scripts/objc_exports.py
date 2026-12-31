"""Generate typed Swift wrappers for C functions in resolved Objective-C headers."""

import re
from collections import defaultdict

from objc_cpu import ANIMATIONS, identifier

SCALAR = {
    "void": ("void", "Void"),
    "double": ("double", "Double"),
    "float": ("float", "Float"),
    "CGFloat": ("double", "CGFloat"),
    "bool": ("_Bool", "Bool"),
    "_Bool": ("_Bool", "Bool"),
    "BOOL": ("_Bool", "Bool"),
    "NSInteger": ("long", "Int"),
    "NSUInteger": ("unsigned long", "UInt"),
    "int": ("int", "Int32"),
    "long": ("long", "Int"),
    "unsigned int": ("unsigned int", "UInt32"),
    "int32_t": ("int", "Int32"),
    "uint32_t": ("unsigned int", "UInt32"),
    "int64_t": ("long long", "Int64"),
    "uint64_t": ("unsigned long long", "UInt64"),
}
OBJECTS = {
    "UIView",
    "CALayer",
    "NSObject",
    "NSString",
    "UIBlurEffect",
    "UITextView",
    "UITabBarItem",
    "UIBarButtonItem",
    "UINavigationItem",
    *ANIMATIONS,
}


def split_type(value):
    optional = "_Nullable" in value
    clean = re.sub(
        r"\b(?:_Nonnull|_Nullable|__weak|__strong|__autoreleasing|const)\b", "", value
    )
    return " ".join(clean.split()), optional


def object_type(value):
    match = re.fullmatch(r"([A-Za-z_]\w*)(?:<([A-Za-z_]\w*)>)? \*", value)
    if not match or match[1] not in OBJECTS:
        return None, None
    return match[1], match[2]


def protocol_decl(name, properties):
    if not properties:
        return None
    clauses = []
    members = []
    for prop in properties:
        key = identifier(prop["name"])
        declared, optional = split_type(prop["type"])
        if declared in SCALAR:
            typ = SCALAR[declared][1]
            default = "false" if typ == "Bool" else "0"
            members.append(f"public var {key}: {typ} = {default}")
        elif declared == "UIView *" and optional:
            typ = "UIView?"
            members.append(f"public weak var {key}: UIView?")
        else:
            return None
        clauses.append(
            f"var {key}: {typ} " + ("{ get }" if prop["readonly"] else "{ get set }")
        )
    code = [
        f"public protocol {identifier(name)}: AnyObject {{",
        *clauses,
        "}",
        f"public final class STView_{name}: UIView, {name} {{",
        *members,
        "}",
    ]
    return "\n".join(code)


def function(module, record, protocols, callbacks):
    import objc_members

    setup = []
    fn = identifier(record["name"])
    cname = f"st_{module}_{fn}"
    params = []
    arguments = []
    native = []
    call = []
    cleanup = []
    for i, typ in enumerate(record["args"]):
        base, optional = split_type(typ)
        key = f"a{i}"
        if base in SCALAR:
            c, swift = SCALAR[base]
            native.append(key)
            call.append(key)
        elif base in callbacks and not optional:
            c = "STCallback"
            swift, before, value, expr = objc_members.string_arg(key, callbacks[base])
            setup.append(before)
            native.append(value)
            call.append(expr)
        elif base == "NSString *":
            c, swift = "const char *", "String"
            native.append(f"({key} ? [NSString stringWithUTF8String:{key}] : nil)")
            call.append(key)
        else:
            obj, proto = object_type(base)
            if not obj or proto:
                return None
            c, swift = "void *", obj
            if obj == "NSObject":
                swift = "STObject"
            native.append(f"(__bridge {obj} *){key}")
            suffix = "?" if optional else ""
            if obj in ANIMATIONS or obj == "NSObject":
                call.append(f"{key}{suffix}.handle")
            elif obj in (
                "CALayer",
                "UIView",
                "UITextView",
                "UITabBarItem",
                "UIBarButtonItem",
                "UINavigationItem",
            ):
                call.append(f"{key}{suffix}.stNativeHandle")
                cleanup.append(f"defer {{ {key}{suffix}.stReadNative() }}")
            else:
                return None
        params.append(c + " " + key)
        arguments.append(f"_ {key}: {swift}" + ("?" if optional else ""))
    invoke = fn + "(" + ", ".join(native) + ")"
    result, nullable = split_type(record["result"])
    bridge = cname + "(" + ", ".join(call) + ")"
    lines = list(cleanup)
    if result in SCALAR:
        ctype, swift = SCALAR[result]
        statement = ("" if result == "void" else "return ") + invoke + ";"
        lines.append(("" if result == "void" else "return ") + bridge)
    elif result == "NSBundle *":
        ctype = "char *"
        swift = "Bundle"
        statement = f'NSBundle *b={invoke}; if (b==[NSBundle mainBundle]) return strdup(""); return b ? strdup(b.bundlePath.UTF8String) : NULL;'
        fail = (
            "return nil"
            if nullable
            else 'preconditionFailure("Missing non-null bundle")'
        )
        lines.extend(
            [
                f"guard let p={bridge} else {{ {fail} }}",
                "defer { st_free(p) }",
                "if p.pointee == 0 { return Bundle.main }",
                "return Bundle(path:String(cString:p))" + ("" if nullable else "!"),
            ]
        )
    elif result in ("SEL", "NSString *"):
        ctype = "char *"
        swift = "Selector" if result == "SEL" else "String"
        string = f"NSStringFromSelector({invoke})" if result == "SEL" else invoke
        statement = f"NSString *s={string}; return s ? strdup(s.UTF8String) : NULL;"
        fail = (
            "return nil"
            if nullable
            else 'preconditionFailure("Missing non-null string")'
        )
        lines.extend(
            [
                f"guard let p={bridge} else {{ {fail} }}",
                "defer { st_free(p) }",
                "return "
                + (
                    "Selector(String(cString:p))"
                    if result == "SEL"
                    else "String(cString:p)"
                ),
            ]
        )
    else:
        obj, proto = object_type(result)
        if not obj:
            return None
        ctype = "void *"
        swift = obj
        statement = f"return (__bridge_retained void *){invoke};"
        fail = (
            "return nil"
            if nullable
            else 'preconditionFailure("Missing non-null Objective-C object")'
        )
        lines.append(f"guard let p={bridge} else {{ {fail} }}")
        if obj in ANIMATIONS:
            cast = "" if obj == "CAAnimation" else " as! " + obj
            lines.append(f"return CAAnimation.stBridge(p){cast}")
        elif obj == "NSObject":
            swift = "STObject"
            lines.append("return STObject(retained:p)")
        elif obj == "UIView":
            if proto and proto not in protocols:
                return None
            if proto:
                swift = f"(UIView & {proto})"
                lines.append(f"let view=STView_{proto}(frame:.zero)")
                lines.append("view.stBindNative(STObject(retained:p))")
                lines.append("return view")
            else:
                lines.append("return UIView.stNativeView(STObject(retained:p))")
        elif obj == "UIBlurEffect":
            lines.append("return UIBlurEffect(stNative:STObject(retained:p))")
        else:
            return None
    proto = f"{ctype} {cname}({', '.join(params) or 'void'})"
    implementation = (
        proto + " { @autoreleasepool { " + " ".join(setup) + statement + " } }"
    )
    result_type = swift + ("?" if nullable else "")
    method = (
        f"public func {fn}({', '.join(arguments)}) -> {result_type} {{\n    "
        + "\n    ".join(lines)
        + "\n}"
    )
    return proto + ";", implementation, method


def generate(module, records, manual):
    identifier(module)
    properties = defaultdict(list)
    for r in records:
        if r["kind"] == 14:
            properties[r["parent"]].append(r)
    protocols = {}
    for r in records:
        if r["kind"] == 13:
            decl = protocol_decl(r["name"], properties[r["name"]])
            if decl:
                protocols[r["name"]] = decl
    import objc_members

    callbacks = objc_members.string_callbacks(records)
    exported = {}
    unsupported = {}
    for r in records:
        if r["kind"] != 8 or r["name"] in manual:
            continue
        code = function(module, r, protocols, callbacks)
        if code:
            exported[r["name"]] = code
        else:
            unsupported[r["name"]] = [r["result"], *r["args"]]
    declarations = []
    implementations = []
    swift = ["#if ST_GRAPHICS", *protocols.values()]
    for h, m, s in exported.values():
        declarations.append(h)
        implementations.append(m)
        swift.append(s)
    swift.append("#endif")
    report = {
        "functions": list(exported),
        "unbound": unsupported,
        "protocols": list(protocols),
    }
    return (
        "\n".join(declarations),
        "\n".join(implementations),
        "\n\n".join(swift),
        report,
    )
