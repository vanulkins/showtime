"""Lower supported Objective-C category members to typed, owned calls."""

import re
from collections import defaultdict
from pathlib import Path

from objc_cpu import identifier
from objc_exports import SCALAR, split_type

RECEIVERS = {
    "UIView",
    "UIControl",
    "UIButton",
    "UIScrollView",
    "UITextView",
    "UIWindow",
    "CALayer",
    "UIViewController",
    "UINavigationController",
    "UITabBarItem",
    "UIBarButtonItem",
    "UINavigationItem",
}
CLOSURES = {
    "void": ("void", "Void", "return 0", ""),
    "_Bool": ("_Bool", "Bool", None, None),
    "BOOL": ("BOOL", "Bool", None, None),
    "CGFloat": ("CGFloat", "CGFloat", None, None),
    "double": ("double", "Double", None, None),
}
PRELUDE = r"""
@interface STCallbackLifetime : NSObject {
    @public STCallback callback;
}
+ (instancetype)own:(STCallback)value;
@end
@implementation STCallbackLifetime
+ (instancetype)own:(STCallback)value {
    if (!value.context) return nil;
    STCallbackLifetime *holder=[STCallbackLifetime new];
    holder->callback=value;
    return holder;
}
- (void)dealloc {
    if (callback.drop) callback.drop(callback.context);
}
@end
"""


def lowercase(s):
    return s[:1].lower() + s[1:]


SWIFT_KEYWORDS = {
    "associatedtype", "class", "deinit", "enum", "extension", "fileprivate",
    "func", "import", "init", "inout", "internal", "let", "open", "operator",
    "private", "protocol", "public", "rethrows", "static", "struct", "subscript",
    "typealias", "var", "break", "case", "continue", "default", "defer", "do",
    "else", "fallthrough", "for", "guard", "if", "in", "repeat", "return",
    "switch", "where", "while", "as", "Any", "catch", "false", "is", "nil",
    "super", "self", "Self", "throw", "throws", "true", "try",
}


def swift_ref(name):
    return "`" + name + "`" if name in SWIFT_KEYWORDS else name


def swift_method_shape(selector):
    """Approximate the Swift importer's labels for an Objective-C selector."""
    if not selector.endswith(":"):
        return selector, []
    parts = selector.rstrip(":").split(":")
    first = parts[0]
    base, label, local = first, "_", "a0"
    index = first.rfind("With")
    if index > 0:
        prefix, rest = first[:index], first[index + 4 :]
        if rest[:1].isupper():
            base = prefix
            label = "with"
            local = lowercase(rest)
    shape = [(label, local)]
    for part in parts[1:]:
        shape.append((part, part))
    return base, shape


def enum_types(records):
    values = defaultdict(list)
    result = {}
    for r in records:
        if r["kind"] == 7:
            values[r["parent"]].append((r["name"], r["value"]))
    for r in records:
        if r["kind"] != 5 or not r["name"] or not values[r["name"]]:
            continue
        name = identifier(r["name"])
        if r["integer"] not in SCALAR:
            continue
        c, swift = SCALAR[r["integer"]]
        header = Path(r["header"]).read_text()
        option = re.search(
            r"\b(?:NS|CF)_OPTIONS\s*\([^,]+,\s*" + re.escape(name) + r"\s*\)", header
        )
        conform = "OptionSet" if option else "RawRepresentable,Hashable"
        code = [
            f"public struct {name}:{conform} {{",
            f"public let rawValue:{swift}",
            f"public init(rawValue:{swift}) {{ self.rawValue=rawValue }}",
        ]
        for key, value in values[name]:
            short = (
                key[len(name) :]
                if key.startswith(name) and len(key) > len(name)
                else key
            )
            if short[:1].isdigit():
                short = key
            code.append(
                f"public static let '{identifier(lowercase(short))}'=Self(rawValue:{value})".replace(
                    "'", "`"
                )
            )
        code.append("}")
        result[name] = c, "\n".join(code)
    return result


def callback_type(typ):
    match = re.fullmatch(r"(\w+)\s*\(\s*\^\s*\)\s*\((void|CGPoint)?\)", typ)
    if not match or match[1] not in CLOSURES:
        return None
    objc, swift, _, _ = CLOSURES[match[1]]
    point = match[2] == "CGPoint"
    return objc, swift, point


def callback_argument(cb, key):
    objc, swift, point = cb
    label = "CGPoint" if point else ""
    kind = f"(({label})->{swift})"
    block = f"{objc} (^)({label or 'void'})"
    fields = "CGPoint p" if point else "void"
    args = "p.x,p.y" if point else "0,0"
    invoke = f"body({'CGPoint(x:x,y:y)' if point else ''})"
    if swift == "Void":
        body = invoke + "; return 0"
    elif swift == "Bool":
        body = f"return {invoke} ? 1:0"
    else:
        body = f"return Double({invoke})"
    decl = f"STCallbackLifetime *box_{key}=[STCallbackLifetime own:{key}];"
    call = f"box_{key}->callback.call(box_{key}->callback.context,{args})"
    statement = call + ";" if swift == "Void" else f"return ({objc}){call};"
    native = f"(box_{key} ? ^{objc}({fields}) {{ {statement} }} : ({block})0)"
    swiftCall = f"stCallback({key}.map {{ body in {{ x,y in {body} }} }})"
    return kind, decl, native, swiftCall


def view_types(module,records):
    """Bind project UIView subclasses to their actual native initializers."""
    result={}
    entries=[]
    for r in records:
        if r["kind"]!=11 or r.get("superclass")!="UIView":continue
        name=identifier(r["name"])
        if name in result:continue
        result[name]="UIView"
        token=f"st_{module}_{name}_view"
        h=f"void *{token}(double x,double y,double w,double h)"
        m=h+" { @autoreleasepool { return (__bridge_retained void *)[["+name+" alloc] initWithFrame:CGRectMake(x,y,w,h)]; } }"
        code=f"""open class {name}:UIView {{
    public override init(frame:CGRect) {{
        super.init(frame:frame)
        let native={token}(frame.origin.x,frame.origin.y,frame.size.width,frame.size.height)
        stBindNative(STObject(retained:native))
    }}
    public required init?(coder:NSCoder) {{ return nil }}
}}"""
        entries.append((h+";",m,code,""))
    return result,entries


def static_property(module,record):
    cls=identifier(record["receiver"])
    prop=identifier(record["name"])
    token=f"st_{module}_{cls}_static_{prop}"
    getter=identifier(record["getter"] or prop)
    setter=identifier((record["setter"] or "set"+prop[:1].upper()+prop[1:]+":").rstrip(":"))
    typ,_=split_type(record["type"])
    if typ not in SCALAR:return None
    c,swift=SCALAR[typ]
    h=f"{c} {token}(void)"
    m=h+" { @autoreleasepool { return ["+cls+" "+getter+"]; } }"
    h+=";"
    body=f"get {{ {token}() }}"
    if not record["readonly"]:
        decl=f"void {token}_set({c} v)"
        h+="\n"+decl+";"
        m+="\n"+decl+" { @autoreleasepool { ["+cls+" "+setter+":v]; } }"
        body+=f" set {{ {token}_set(newValue) }}"
    return h,m,f"public extension {cls} {{ static var {prop}:{swift} {{ {body} }} }}",""


def property_code(module, r, enums, classes=()):
    cls = identifier(r["receiver"])
    prop = identifier(r["name"])
    token = f"st_{module}_{cls}_{prop}"
    getter = identifier(r["getter"] or prop)
    setter = identifier(
        (r["setter"] or "set" + prop[:1].upper() + prop[1:] + ":").rstrip(":")
    )
    receiver = f"((__bridge {cls} *)ptr)"
    typ, nullable = split_type(r["type"])
    cb = callback_type(typ)
    extra_h, extra_m = "", ""
    set_prefix = ""
    enum_used = ""
    set_decl = None
    set_impl = None
    set_call = None
    if typ in SCALAR:
        c, swift = SCALAR[typ]
        get_decl = f"{c} {token}_get(void *ptr)"
        get_impl = f"{get_decl} {{ @autoreleasepool {{ return [{receiver} {getter}]; }} }}"
        get_body = f"return {token}_get(stNativeHandle)"
        set_decl = f"void {token}_set(void *ptr, {c} v)"
        set_impl = f"{set_decl} {{ @autoreleasepool {{ [{receiver} {setter}:v]; }} }}"
        set_call = "newValue"
    elif typ in enums:
        c = enums[typ][0]
        swift = typ
        get_decl = f"{c} {token}_get(void *ptr)"
        get_impl = f"{get_decl} {{ @autoreleasepool {{ return [{receiver} {getter}]; }} }}"
        get_body = f"return {swift}(rawValue:{token}_get(stNativeHandle))"
        set_decl = f"void {token}_set(void *ptr, {c} v)"
        set_impl = (
            f"{set_decl} {{ @autoreleasepool {{ [{receiver} {setter}:({typ})v]; }} }}"
        )
        set_call = "newValue.rawValue"
        enum_used = typ
    elif typ.endswith(" *") and typ[:-2] in classes:
        obj = typ[:-2]
        swift = obj + ("?" if nullable else "")
        get_decl = f"void *{token}_get(void *ptr)"
        get_impl = (
            f"{get_decl} {{ @autoreleasepool {{ return (__bridge_retained void *)"
            f"[{receiver} {getter}]; }} }}"
        )
        if nullable:
            get_body = (
                f"guard let p={token}_get(stNativeHandle) else {{ return nil }}\n"
                f"return {obj}(retained:p)"
            )
            set_call = "newValue?.handle"
        else:
            get_body = (
                f"guard let p={token}_get(stNativeHandle) else {{ "
                f'preconditionFailure("Missing non-null Objective-C object") }}\n'
                f"return {obj}(retained:p)"
            )
            set_call = "newValue.handle"
        set_decl = f"void {token}_set(void *ptr, void *v)"
        set_impl = (
            f"{set_decl} {{ @autoreleasepool {{ [{receiver} {setter}:"
            f"(__bridge {typ})v]; }} }}"
        )
    elif typ == "NSString *":
        swift = "String" + ("?" if nullable else "")
        get_decl = f"char *{token}_get(void *ptr)"
        get_impl = (
            f"{get_decl} {{ @autoreleasepool {{ NSString *s=[{receiver} {getter}]; "
            f"return s ? strdup(s.UTF8String) : NULL; }} }}"
        )
        fail = (
            "return nil"
            if nullable
            else 'preconditionFailure("Missing non-null string")'
        )
        get_body = (
            f"guard let p={token}_get(stNativeHandle) else {{ {fail} }}\n"
            f"defer {{ st_free(p) }}\nreturn String(cString:p)"
        )
        set_decl = f"void {token}_set(void *ptr, const char *v)"
        set_impl = (
            f"{set_decl} {{ @autoreleasepool {{ [{receiver} {setter}:"
            f"(v ? [NSString stringWithUTF8String:v] : nil)]; }} }}"
        )
        set_call = "newValue"
    elif typ in ("CGSize", "CGPoint", "CGRect"):
        swift = typ
        if typ == "CGPoint":
            access, labels, factory = ["x", "y"], ["x", "y"], "CGPointMake"
        elif typ == "CGSize":
            access, labels, factory = ["width", "height"], ["width", "height"], "CGSizeMake"
        else:
            access = ["origin.x", "origin.y", "size.width", "size.height"]
            labels, factory = ["x", "y", "width", "height"], "CGRectMake"
        names = [f"a{j}" for j in range(len(access))]
        get_decl = (
            f"void {token}_get(void *ptr, "
            + ", ".join("double *" + n for n in names)
            + ")"
        )
        get_impl = (
            f"{get_decl} {{ @autoreleasepool {{ {typ} v=[{receiver} {getter}]; "
            + " ".join(f"*{n}=v.{path};" for n, path in zip(names, access))
            + " } }"
        )
        get_body = (
            "var " + ", ".join(f"{n}: Double = 0" for n in names) + "\n"
            + f"{token}_get(stNativeHandle, " + ", ".join("&" + n for n in names) + ")\n"
            + f"return {typ}("
            + ", ".join(f"{label}: {n}" for label, n in zip(labels, names))
            + ")"
        )
        set_decl = (
            f"void {token}_set(void *ptr, " + ", ".join("double " + n for n in names) + ")"
        )
        set_impl = (
            f"{set_decl} {{ @autoreleasepool {{ [{receiver} {setter}:{factory}("
            + ",".join(names)
            + ")]; } }"
        )
        set_call = ", ".join(f"newValue.{path}" for path in access)
    elif cb and nullable:
        objc, st, point = cb
        kind, before, rhs, call = callback_argument(cb, "v")
        swift = kind + "?"
        c = "void *"
        get_decl = f"void *{token}_get(void *ptr)"
        get_impl = (
            f"{get_decl} {{ @autoreleasepool {{ return (__bridge_retained void *)"
            f"[{receiver} {getter}]; }} }}"
        )
        arg = ", double x, double y" if point else ""
        passargs = "CGPointMake(x,y)" if point else ""
        extra_h = (
            f"{objc if st == 'Void' else SCALAR[objc][0]} {token}_invoke(void *p{arg})"
        )
        result = "" if st == "Void" else "return "
        extra_m = (
            extra_h
            + f" {{ {objc} (^block)({'CGPoint' if point else 'void'})=(__bridge id)p; {result}block({passargs}); }}"
        )
        extra_h += ";"
        invoke = (
            f"{token}_invoke(owned.handle"
            + (", Double(point.x),Double(point.y)" if point else "")
            + ")"
        )
        get_body = (
            f"guard let p={token}_get(stNativeHandle) else {{ return nil }}\n"
            f"let owned=STObject(retained:p)\nreturn {{ "
            + ("point in " if point else "")
            + invoke
            + " }"
        )
        set_prefix = before
        set_decl = f"void {token}_set(void *ptr, STCallback v)"
        set_impl = (
            f"{set_decl} {{ @autoreleasepool {{ {set_prefix} "
            f"[{receiver} {setter}:{rhs}]; }} }}"
        )
        set_call = call.replace("v.map", "newValue.map")
    else:
        return None
    h = get_decl + ";\n" + extra_h
    m = get_impl + "\n" + extra_m
    swift_lines = [f"public extension {cls} {{", f"var {prop}:{swift} {{"]
    if "\n" in get_body:
        swift_lines.append("get {")
        swift_lines.extend("    " + line for line in get_body.splitlines())
        swift_lines.append("}")
    else:
        swift_lines.append(f"get {{ {get_body} }}")
    if not r["readonly"]:
        h += "\n" + set_decl + ";"
        m += "\n" + set_impl
        swift_lines.append(
            f"set {{ {token}_set(stNativeHandle, {set_call}); stReadNative() }}"
        )
    swift_lines.extend(["}", "}"])
    return h, m, "\n".join(swift_lines), enum_used


def string_callbacks(records):
    callbacks = set()
    for r in records:
        if r["kind"] == 20:
            base, _ = split_type(r["underlying"])
            if re.fullmatch(
                r"void \(\^\)\(NSString \*(?:\s*,\s*(?:_Bool|BOOL))?\)", base
            ):
                callbacks.add((r["name"], "," in base))
    return dict(callbacks)


def string_arg(key, flag):
    st = "@escaping (String?" + (",Bool" if flag else "") + ")->Void"
    setup = f"STCallbackLifetime *box_{key}=[STCallbackLifetime own:{key}];"
    params = "NSString *text" + (", bool flag" if flag else "")
    native = (
        f"^void({params}) {{ box_{key}->callback.stringCall(box_{key}->callback.context,text.UTF8String,"
        + ("flag" if flag else "0")
        + "); }"
    )
    call = (
        f"stStringCallback({key})"
        if flag
        else "stStringCallback { text,_ in " + key + "(text) }"
    )
    return st, setup, native, call


def method_code(module, r, callbacks, classes, views=()):
    cls = identifier(r["receiver"])
    selector = r["name"]
    parts = [identifier(x) for x in selector.rstrip(":").split(":")]
    if (
        cls == "NSObject"
        and len(r["args"]) == 1
        and r["args"][0].startswith("Class ")
        and r["result"] in ("_Bool", "BOOL")
    ):
        return class_method(module, parts[0])
    if (cls not in RECEIVERS and cls not in views) or r["result"] not in SCALAR:
        return None
    if len(r["args"]) > len(parts) or parts[0].startswith("init"):
        return None
    is_static = r["kind"] == 17
    token = (
        f"st_{module}_{cls}_"
        + ("class_" if is_static else "")
        + selector.replace(":", "_")
    )
    c, swift = SCALAR[r["result"]]
    result = "" if c == "void" else "return "
    args = []
    decl = [] if is_static else ["void *ptr"]
    values = [] if is_static else ["stNativeHandle"]
    before = []
    native = []
    for i, raw in enumerate(r["args"]):
        base, optional = split_type(raw)
        key = f"a{i}"
        cb = callback_type(base)
        if base in SCALAR:
            kind, st = SCALAR[base]
            rhs = key
            call = key
        elif base.endswith(" *") and (base[:-2] in RECEIVERS or base[:-2] in views):
            kind = "void *"
            st = base[:-2] + ("?" if optional else "")
            rhs = f"(__bridge {base}){key}"
            call = key + ("?" if optional else "") + ".stNativeHandle"
        elif base.endswith(" *") and base[:-2] in classes:
            kind = "void *"
            st = base[:-2] + ("?" if optional else "")
            rhs = f"(__bridge {base}){key}"
            call = key + ("?" if optional else "") + ".handle"
        elif base in callbacks and not optional:
            kind = "STCallback"
            st, pre, rhs, call = string_arg(key, callbacks[base])
            before.append(pre)
        elif cb and not optional:
            kind = "STCallback"
            st, pre, rhs, call = callback_argument(cb, key)
            st = "@escaping " + st
            call = call.replace(key + ".map", "Optional(" + key + ").map")
            before.append(pre)
        elif cb and optional:
            kind = "STCallback"
            st, pre, rhs, call = callback_argument(cb, key)
            st += "?"
            before.append(pre)
        else:
            return None
        label = "_" if not i else parts[i]
        args.append(f"{label} {key}:{st}")
        decl.append(f"{kind} {key}")
        values.append(call)
        native.append(f"{parts[i]}:{rhs}")
    h = f"{c} {token}({', '.join(decl) or 'void'})"
    target = cls if is_static else f"(__bridge {cls} *)ptr"
    invoke = f"[{target} " + (" ".join(native) if native else parts[0]) + "]"
    m = (
        h
        + " { @autoreleasepool { "
        + " ".join(before)
        + " "
        + result
        + invoke
        + "; } }"
    )
    name = parts[0]
    if len(args) == 1:
        # The Swift importer drops a redundant argument type suffix.
        first, _ = split_type(r["args"][0])
        if first.endswith(" *") and first[:-2] in classes:
            suffix = first[:-2].removeprefix(cls)
            if suffix and name.endswith(suffix) and len(name) > len(suffix):
                name = name[: -len(suffix)]
    if name.endswith("Block") and args and "@escaping" in args[0]:
        name = name[:-5]
    dispatch = "static " if is_static else ""
    cleanup = "" if is_static else "    defer { stReadNative() }\n"
    s = f"public extension {cls} {{\n{dispatch}func {name}({', '.join(args)}) -> {swift} {{\n{cleanup}    {result}{token}({', '.join(values)})\n}}\n}}"
    return h + ";", m, s, ""


def class_method(module, name):
    token = f"st_{module}_NSObject_{name}"
    shortened = name.replace("ObjectIs", "Is")
    if shortened.endswith("OfClass"):
        shortened = shortened[:-7] + "(of"
    else:
        shortened += "(_"
    h = f"_Bool {token}(void *ptr, const char *name)"
    m = (
        h
        + " { @autoreleasepool { Class type=NSClassFromString([NSString stringWithUTF8String:name]); return type && [(__bridge NSObject *)ptr "
        + name
        + ":type]; } }"
    )
    names = ",".join('"' + x + '"' for x in sorted(RECEIVERS))
    s = (
        "public extension NSObject {\nfunc " + shortened + " kind:AnyClass)->Bool {\n"
        "let name=String(describing:kind)\n"
        "guard let peer=self as? STNativeProviding, ["
        + names
        + "].contains(name) else { return isKind(of:kind) }\n"
        "return " + token + "(peer.stNativeHandle,name)\n}\n}"
    )
    return h + ";", m, s, ""


def class_method_code(module, r, enums, classes):
    cls = identifier(r["receiver"])
    selector = r["name"]
    if selector.startswith("init") or selector == "dealloc":
        return None
    base, shape = swift_method_shape(selector)
    if len(r["args"]) != len(shape):
        return None
    is_static = r["kind"] == 17
    token = (
        f"st_{module}_{cls}_"
        + ("class_" if is_static else "")
        + selector.replace(":", "_")
    )
    c_params = [] if is_static else ["void *ptr"]
    swift_params = []
    swift_calls = [] if is_static else ["stNativeHandle"]
    native = []
    wraps = []
    parts = selector.rstrip(":").split(":")
    for i, raw in enumerate(r["args"]):
        kind, optional = split_type(raw)
        key = f"a{i}"
        suffix = "?" if optional else ""
        label, local = shape[i]
        local_name = swift_ref(local)
        if kind in SCALAR:
            c, sw = SCALAR[kind]
            swift_type = sw + suffix
            c_params.append(c + " " + key)
            swift_calls.append(local_name)
            native.append(key)
        elif kind in enums:
            if optional:
                return None
            c = enums[kind][0]
            swift_type = kind
            c_params.append(c + " " + key)
            swift_calls.append(local_name + ".rawValue")
            native.append(f"({kind}){key}")
        elif kind.endswith(" *") and kind[:-2] in classes:
            obj = kind[:-2]
            swift_type = obj + suffix
            c_params.append("void *" + key)
            swift_calls.append(local_name + ("?.handle" if optional else ".handle"))
            native.append(f"(__bridge {kind}){key}")
        elif kind == "NSString *":
            swift_type = "String" + suffix
            c_params.append("const char *" + key)
            swift_calls.append(local_name)
            native.append(f"({key} ? [NSString stringWithUTF8String:{key}] : nil)")
        elif kind in ("uint8_t *", "const uint8_t *"):
            const = kind.startswith("const ")
            swift_type = (
                "UnsafePointer<UInt8>" if const else "UnsafeMutablePointer<UInt8>"
            ) + suffix
            c_params.append(kind + " " + key)
            swift_calls.append(local_name)
            native.append(key)
        elif kind == "NSData *":
            swift_type = "Data" + suffix
            c_params.extend(
                [
                    "const void *" + key + "_bytes",
                    "unsigned long " + key + "_length",
                ]
            )
            swift_calls.extend([key + "_bytes", key + "_length"])
            native.append(
                f"({key}_bytes ? [NSData dataWithBytes:{key}_bytes length:{key}_length] : nil)"
            )
            wraps.append(("data", key, local_name))
        elif kind == "NSDictionary *":
            swift_type = "[AnyHashable:Any]" + suffix
            c_params.append("const char *" + key + "_json")
            swift_calls.append(f"stDictionaryJSON({local_name})")
            native.append(f"(__bridge_transfer NSDictionary *)st_json_dictionary({key}_json)")
        else:
            return None
        prefix = "_ " if label == "_" else swift_ref(label) + " "
        swift_params.append(prefix + local_name + ": " + swift_type)
        native[-1] = parts[i] + ":" + native[-1]
    result, nullable = split_type(r["result"])
    is_void = result == "void"
    if is_void:
        c_return, swift_return = "void", "Void"
    elif result in SCALAR:
        c_return, swift_return = SCALAR[result]
    elif result in enums:
        c_return = enums[result][0]
        swift_return = result + ("?" if nullable else "")
    elif result.endswith(" *") and result[:-2] in classes:
        c_return = "void *"
        swift_return = result[:-2] + ("?" if nullable else "")
    elif result == "NSString *":
        c_return = "char *"
        swift_return = "String" + ("?" if nullable else "")
    else:
        return None
    decl = f"{c_return} {token}({', '.join(c_params) or 'void'})"
    target = cls if is_static else f"(__bridge {cls} *)ptr"
    invoke = f"[{target} " + (" ".join(native) if native else selector) + "]"
    if is_void:
        c_body = invoke + ";"
    elif result == "NSString *":
        c_body = f"NSString *s={invoke}; return s ? strdup(s.UTF8String) : NULL;"
    elif c_return == "void *":
        c_body = f"return (__bridge_retained void *){invoke};"
    else:
        c_body = f"return {invoke};"
    implementation = f"{decl} {{ @autoreleasepool {{ {c_body} }} }}"
    call = token + "(" + ", ".join(swift_calls) + ")"
    ret = "" if is_void else "return "
    for wrap, key, local in reversed(wraps):
        if wrap == "data":
            call = (
                f"stWithData({local}) {{ {key}_bytes, {key}_length in {ret}{call} }}"
            )
        else:
            call = f"stWithDictionary({local}) {{ {key}_ptr in {ret}{call} }}"
    if is_void:
        swift_body = "    " + call
    elif result in SCALAR:
        swift_body = "    return " + call
    elif result in enums:
        body = f"{result}(rawValue: {call})"
        swift_body = "    return " + (f"Optional({body})" if nullable else body)
    elif result == "NSString *":
        fail = (
            "return nil"
            if nullable
            else 'preconditionFailure("Missing non-null string")'
        )
        swift_body = (
            f"    guard let p = {call} else {{ {fail} }}\n"
            "    defer { st_free(p) }\n"
            "    return String(cString:p)"
        )
    else:
        obj = result[:-2]
        fail = (
            "return nil"
            if nullable
            else 'preconditionFailure("Missing non-null Objective-C object")'
        )
        swift_body = (
            f"    guard let p = {call} else {{ {fail} }}\n"
            f"    return {obj}(retained:p)"
        )
    dispatch = "static " if is_static else ""
    cleanup = "" if is_static else "    defer { stReadNative() }\n"
    swift = (
        f"public extension {cls} {{\n{dispatch}func {swift_ref(base)}("
        + ", ".join(swift_params)
        + f") -> {swift_return} {{\n{cleanup}{swift_body}\n}}\n}}"
    )
    return decl + ";", implementation, swift, ""


def generate(module, records, references=None, required=()):
    enums = enum_types(records)
    callbacks = string_callbacks(records)
    import objc_types

    classes, initializers, init_names = objc_types.generate(
        module, records, enums, references, required
    )
    views, native_entries = view_types(module, records)
    records = [
        dict(r, receiver=r.get("receiver") or r["parent"])
        if r["kind"] in (14, 16, 17)
        and (r.get("parent") in views or r.get("parent") in classes)
        else r
        for r in records
    ]
    entries = [*native_entries, *[(*code, "") for code in initializers]]
    needed_enums = set()
    for r in records:
        for typ in [r.get("type"), r.get("result"), *r.get("args", [])]:
            if not typ:
                continue
            base, _ = split_type(typ)
            if base in enums:
                needed_enums.add(base)
    if references is not None:
        for name in enums:
            if name in references:
                needed_enums.add(name)
    blocked = defaultdict(set)
    reported = list(init_names)
    unsupported = []
    for r in records:
        receiver = r.get("receiver")
        if not receiver or r["kind"] != 14:
            continue
        blocked[receiver].update([r["getter"], r["setter"]])
        custom = receiver in classes
        if custom and references is not None:
            names = {r["name"], r.get("getter") or "", (r.get("setter") or "").rstrip(":")}
            if not names & references:
                continue
        code = (
            property_code(module, r, enums, classes)
            if (receiver in RECEIVERS or receiver in views or custom)
            and not r["class"]
            else None
        )
        if r.get("class") and (receiver in RECEIVERS or receiver in views):
            code = static_property(module, r)
        label = receiver + "." + r["name"]
        if not code:
            unsupported.append(label)
            continue
        reported.append(label)
        entries.append(code)
        if code[3]:
            needed_enums.add(code[3])
    for r in records:
        receiver = r.get("receiver")
        if not receiver or r["kind"] not in (16, 17) or r["name"] in blocked[receiver]:
            continue
        custom = receiver in classes
        if custom:
            if r["name"].startswith("init") or r["name"] == "dealloc":
                continue
            base, _ = swift_method_shape(r["name"])
            if references is not None and base not in references:
                continue
            code = class_method_code(module, r, enums, classes)
        else:
            code = method_code(module, r, callbacks, classes, views)
        label = receiver + "." + r["name"]
        if code:
            reported.append(label)
            entries.append(code)
        else:
            unsupported.append(label)
    h = "\n".join(e[0] for e in entries)
    m = "\n".join(e[1] for e in entries)
    s = [
        "#if ST_GRAPHICS",
        *(enums[name][1] for name in sorted(needed_enums)),
        *(e[2] for e in entries),
        "#endif",
    ]
    return h, m, "\n".join(s), reported, unsupported