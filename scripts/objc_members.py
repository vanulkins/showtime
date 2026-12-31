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


def property_code(module, r, enums):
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
    extra_h, extra_m, extra_s = "", "", ""
    before = ""
    if typ in SCALAR:
        c, swift = SCALAR[typ]
        res = f"return [{receiver} {getter}];"
        get = f"return {token}_get(stNativeHandle)"
        rhs = "v"
        value = "newValue"
    elif typ in enums:
        c = enums[typ][0]
        swift = typ
        res = f"return [{receiver} {getter}];"
        get = f"return {swift}(rawValue:{token}_get(stNativeHandle))"
        rhs = "v"
        value = "newValue.rawValue"
        extra_s = typ
    elif cb and nullable:
        objc, st, point = cb
        kind, before, rhs, call = callback_argument(cb, "v")
        swift = kind + "?"
        c = "void *"
        res = f"return (__bridge_retained void *)[{receiver} {getter}];"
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
        get = (
            f"guard let p={token}_get(stNativeHandle) else {{ return nil }}\nlet owned=STObject(retained:p)\nreturn {{ "
            + ("point in " if point else "")
            + invoke
            + " }"
        )
        value = call.replace("v.map", "newValue.map")
    else:
        return None
    h = f"{c} {token}_get(void *ptr)"
    m = h + " { @autoreleasepool { " + res + " } }\n" + extra_m
    h += ";\n" + extra_h
    s = f"public extension {cls} {{\nvar {prop}:{swift} {{\nget {{ {get} }}\n"
    if not r["readonly"]:
        decl = f"void {token}_set(void *ptr, {'STCallback' if cb else c} v)"
        h += "\n" + decl + ";"
        m += (
            "\n"
            + decl
            + " { @autoreleasepool { "
            + before
            + f" [{receiver} {setter}:{rhs}];"
            + " } }"
        )
        s += f"set {{ {token}_set(stNativeHandle,{value}); stReadNative() }}\n"
    return h, m, s + "}\n}", extra_s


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


def generate(module, records):
    enums = enum_types(records)
    callbacks = string_callbacks(records)
    import objc_types

    classes, initializers, init_names = objc_types.generate(module, records)
    views,native_entries=view_types(module,records)
    records=[dict(r,receiver=r["parent"]) if r["kind"] in (14,16,17) and r.get("parent") in views else r for r in records]
    entries = [*native_entries,*[(*code, "") for code in initializers]]
    used = set()
    blocked = defaultdict(set)
    reported = list(init_names)
    unsupported = []
    for r in records:
        receiver = r.get("receiver")
        if not receiver or r["kind"] != 14:
            continue
        blocked[receiver].update([r["getter"], r["setter"]])
        code = (
            property_code(module, r, enums)
            if (receiver in RECEIVERS or receiver in views) and not r["class"]
            else None
        )
        if r.get("class") and (receiver in RECEIVERS or receiver in views):code=static_property(module,r)
        label = receiver + "." + r["name"]
        if not code:
            unsupported.append(label)
            continue
        reported.append(label)
        entries.append(code)
        if code[3]:
            used.add(code[3])
    for r in records:
        receiver = r.get("receiver")
        if not receiver or r["kind"] not in (16, 17) or r["name"] in blocked[receiver]:
            continue
        code = method_code(module, r, callbacks, classes,views)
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
        *(enums[name][1] for name in sorted(used)),
        *(e[2] for e in entries),
        "#endif",
    ]
    return h, m, "\n".join(s), reported, unsupported
