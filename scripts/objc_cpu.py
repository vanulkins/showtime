"""Compile selected Objective-C files on Linux and expose a narrow C ABI to Swift."""

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path, PurePosixPath

from media_io import sha256

ROOT = Path(__file__).resolve().with_name("objc")
SCALARS = {
    "Double": "double",
    "CGFloat": "double",
    "Bool": "_Bool",
    "Int": "long",
    "Int32": "int",
}


def identifier(name):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", name):
        raise ValueError(f"Invalid Objective-C identifier: {name}")
    return name


def project_path(name):
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or not re.fullmatch(r"[\w./ +@-]+", name)
    ):
        raise ValueError(f"Expected a relative source path: {name}")
    return path


ANIMATIONS = {
    "CAAnimation",
    "CAPropertyAnimation",
    "CABasicAnimation",
    "CASpringAnimation",
}


COMPATIBILITY_HEADER = """#ifndef ST_OBJC_COMPATIBILITY_H
#define ST_OBJC_COMPATIBILITY_H
#ifndef NS_CLOSED_ENUM
#define NS_CLOSED_ENUM(...) NS_ENUM(__VA_ARGS__)
#endif
#endif
"""


def compatibility_header(folder):
    path = folder / "STObjCCompatibility.h"
    path.write_text(COMPATIBILITY_HEADER)
    return ["-include", str(path)]


STATIC_LIBRARY_FIELDS = {"name", "archive", "includes"}


def prepare_static_libraries(repo, spec, folder, hashes):
    """Stage prebuilt .a archives and validate their include directories."""
    raw = spec.get("staticLibraries")
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("staticLibraries must be a list")
    prepared = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError("Each staticLibraries entry must be an object")
        unknown = sorted(set(item) - STATIC_LIBRARY_FIELDS)
        if unknown:
            raise ValueError(
                "Unknown staticLibraries fields: " + ", ".join(unknown)
            )
        name = item.get("name", "static-" + str(index))
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.+-]+", name):
            raise ValueError(f"Invalid static library name: {name!r}")
        value = item.get("archive")
        if not isinstance(value, str) or not value:
            raise ValueError(f"{name}: expected archive path")
        archive = Path(value)
        if archive.is_absolute():
            if archive.suffix != ".a" or not archive.is_file():
                raise ValueError(f"{name}: expected an existing .a archive: {archive}")
            archive = archive.resolve()
        else:
            if ".." in PurePosixPath(value).parts:
                raise ValueError(f"{name}: archive path must stay inside the checkout")
            import source_art

            try:
                data = source_art.blob(repo, value)
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError(f"{name}: cannot read archive {value}") from exc
            target = folder / "static-libraries" / f"{index}-{Path(value).name}"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            archive = target.resolve()
        data = archive.read_bytes()
        if not data.startswith(b"!<arch>\n"):
            raise ValueError(f"{name}: not an ar static library: {archive}")
        hashes[f"staticLibrary:{name}:{archive.name}"] = hashlib.sha256(data).hexdigest()
        includes = item.get("includes", [])
        if not isinstance(includes, list) or not all(
            isinstance(path, str) and path for path in includes
        ):
            raise ValueError(f"{name}: expected includes as directory paths")
        include_dirs = []
        for value in includes:
            directory = Path(value)
            if not directory.is_absolute():
                if ".." in PurePosixPath(value).parts:
                    raise ValueError(
                        f"{name}: include path must stay inside the checkout"
                    )
                directory = repo.root / value
            if not directory.is_dir():
                raise ValueError(f"{name}: include directory not found: {value}")
            include_dirs.append(str(directory.resolve()))
        prepared.append(
            {
                "name": name,
                "path": str(archive),
                "includes": list(dict.fromkeys(include_dirs)),
            }
        )
    return prepared


def wrappers(module, exports):
    """Emit type checked calls. The project header remains the authority for each call."""
    header, body, swift = [], [], ["@_exported import UIKit", "import STBridge"]
    for name, signature in exports.items():
        cname = f"st_{module}_{identifier(name)}"
        result, *params = signature
        args, native, call, decl = [], [], [], []
        for i, typ in enumerate(params):
            key = f"a{i}"
            abi = SCALARS.get(typ, "const char *" if typ == "String" else "void *")
            args.append(f"{abi} {key}")
            decl.append(f"_ {key}: {identifier(typ)}")
            if typ in SCALARS:
                native.append(key)
                call.append(key)
            elif typ == "String":
                native.append(f"[NSString stringWithUTF8String:{key}]")
                call.append(key)
            else:
                native.append(f"(__bridge id){key}")
                call.append(key + ".handle")
        abi = SCALARS.get(result, "void" if result == "Void" else "void *")
        prototype = f"{abi} {cname}({', '.join(args) or 'void'})"
        header.append(prototype + ";")
        invoke = f"{name}({', '.join(native)})"
        bridge = f"{cname}({', '.join(call)})"
        if result == "Void":
            stmt = invoke + ";"
        elif result in SCALARS:
            stmt = f"return {invoke};"
        else:
            stmt = f"return (__bridge_retained void *){invoke};"
            native_result = f"STObject(retained: {bridge})"
            if result in ANIMATIONS:
                cast = "" if result == "CAAnimation" else " as! " + result
                bridge = (
                    f"\n#if ST_GRAPHICS\nreturn CAAnimation.stBridge({bridge}){cast}\n"
                    f"#else\nreturn {native_result}\n#endif\n"
                )
            else:
                bridge = native_result
        body.append(prototype + " { @autoreleasepool { " + stmt + " } }")
        swift.append(
            f"public func {name}({', '.join(decl)}) -> {identifier(result)} {{ {bridge} }}"
        )
    return "\n".join(header), "\n".join(body), "\n".join(swift)


def image_initializers(module, path, source):
    """Expose string-based UIImage category initializers through their actual implementation."""
    result = []
    sections = re.findall(
        r"@interface\s+UIImage\s*\([\w ]*\)(.*?)@end", source, re.DOTALL
    )
    for section in sections:
        methods = re.findall(
            r"-\s*\(\s*instancetype(?:\s+_\w+)?\s*\)\s*initWith([A-Z]\w*)\s*:"
            r"\s*\(\s*NSString\s*\*(?:\s*_\w+)?\s*\)\s*\w+\s*;",
            section,
        )
        for field in methods:
            c_name = f"st_{module}_initWith{identifier(field)}"
            label = field[:1].lower() + field[1:]
            prototype = f"char *{c_name}(const char *name)"
            impl = f"""#import "native/{module}/{path}"
{prototype} {{
    @autoreleasepool {{
        UIImage *image = [[UIImage alloc] initWith{field}:[NSString stringWithUTF8String:name]];
        return image.stAsset ? strdup(image.stAsset.UTF8String) : NULL;
    }}
}}"""
            swift = f"""#if ST_GRAPHICS
extension UIImage {{
    public convenience init?({label} name:String) {{
        guard let ptr = {c_name}(name) else {{ return nil }}
        defer {{ st_free(ptr) }}
        self.init(named:String(cString:ptr))
    }}
}}
#endif"""
            result.append((prototype + ";", impl, swift))
    return result


def build(repo, modules, folder, hashes, env, consumers=None, static_libraries=()):
    prefix = Path(
        os.environ.get(
            "SHOWTIME_OBJC_PREFIX", Path.home() / ".local/opt/showtime-objc-v1"
        )
    ).resolve()
    swift = Path(
        os.environ.get(
            "SHOWTIME_SWIFT_ROOT", Path.home() / ".local/opt/showtime-swift/tool/usr"
        )
    ).resolve()
    if not (prefix / "include/Foundation/Foundation.h").exists():
        raise ValueError("Install GNUstep Base with libobjc2, set SHOWTIME_OBJC_PREFIX")
    clang = swift / "bin/clang"
    if not clang.exists():
        raise ValueError(
            "Set SHOWTIME_SWIFT_ROOT to the Swift toolchain containing bin/clang"
        )
    headers = folder / "objc-headers"
    headers.mkdir()
    for part in ("dispatch", "os"):
        (headers / part).symlink_to(
            swift / "lib/swift" / part, target_is_directory=True
        )
    compat = compatibility_header(headers)
    lib = swift / "lib/swift/linux"
    extra = swift.parents[1] / "deps/usr/lib/x86_64-linux-gnu"
    gcc = swift.parents[1] / "gcc/usr"
    env["LD_LIBRARY_PATH"] = os.pathsep.join(
        str(d) for d in [prefix / "lib", extra, lib, env.get("LD_LIBRARY_PATH")] if d
    )
    cmd = [
        str(clang),
        "-fobjc-arc",
        "-fblocks",
        "-fobjc-runtime=gnustep-2.0",
        "-fobjc-exceptions",
        "-fexceptions",
        "-DGNUSTEP",
        "-DGNUSTEP_BASE_LIBRARY=1",
        "-DGNUSTEP_RUNTIME=1",
        "-D_NONFRAGILE_ABI=1",
        "-fconstant-string-class=NSConstantString",
        "-I" + str(prefix / "include"),
        "-I" + str(headers),
        "-I" + str(ROOT),
        "-fPIC",
        "-shared",
        *compat,
    ]
    for library in static_libraries:
        for include in library["includes"]:
            cmd.append("-I" + include)
    if gcc.is_dir():
        cmd.append("--gcc-toolchain=" + str(gcc))
    c_files = [str(ROOT / "Bridge.m")]
    separate = []
    needs_cpp = False
    public = [(ROOT / "Bridge.h").read_text()]
    impl = ["#import <UIKit/UIKit.h>", "#include <string.h>", "#import <Bridge.h>"]
    swift_modules = {}
    aliases = set()
    auto_headers = {}
    for name, spec in modules.items():
        identifier(name)
        if name in {
            "Swift",
            "AppHost",
            "Foundation",
            "STBridge",
            "UIKit",
            "AsyncDisplayKit",
        }:
            raise ValueError("Reserved module name")
        src = folder / "native" / name
        extensions = []
        for path in spec["files"]:
            target = src / project_path(path)
            if target.suffix not in (".m", ".h", ".c", ".mm", ".cc", ".cpp", ".hpp"):
                raise ValueError("Select C, C++, Objective-C or Objective-C++ files")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(repo.read(path))
            hashes[path] = repo.blobs[path][0]
            if target.suffix == ".h" and spec.get("autoExport"):
                auto_headers[target.resolve()] = name
            cpp = target.suffix in (".mm", ".cc", ".cpp")
            manual = target.suffix in (".m", ".mm") and spec.get("arc", True) is False
            if cpp or manual:
                separate.append((target, cpp, manual))
                needs_cpp |= cpp
            elif target.suffix == ".hpp":
                continue
            elif target.suffix != ".h":
                c_files.append(str(target))
            elif spec.get("imageInitializers", False):
                for declaration, code, swift_code in image_initializers(
                    name, path, target.read_text()
                ):
                    public.append(declaration)
                    impl.append(code)
                    extensions.append(swift_code)
        for base in spec.get("include", ["."]):
            cmd.append("-I" + str(src / project_path(base)))
        for header in spec.get("imports", []):
            impl.append(f"#import <{project_path(header)}>")
        h, m, s = wrappers(name, spec.get("functions", {}))
        public.append(h)
        impl.append(m)
        aliases.update(identifier(t) for t in spec.get("objectTypes", []))
        swift_modules[name] = ["\n".join([s, *extensions])]
    if auto_headers:
        import clang_sources
        import objc_exports
        import objc_imports
        import objc_structs
        import objc_members

        entry = folder / "header_imports.m"
        entry.write_text("\n".join(line for line in impl if line.startswith("#")))
        records = clang_sources.Reader(swift).scan(entry, cmd[1:], list(auto_headers))
        grouped = {name: [] for name in sorted(set(auto_headers.values()))}
        for record in records:
            grouped[auto_headers[Path(record["header"])]].append(record)
        impl.append(objc_members.PRELUDE)
        reports = {}
        references = (
            None
            if consumers is None
            else {
                word
                for body in consumers
                for word in re.findall(r"\b[A-Za-z_]\w*\b", body)
            }
        )
        for name, declarations in grouped.items():
            declarations, imports, deferred = objc_imports.extract(
                declarations, references
            )
            h, m, s, reports[name] = objc_exports.generate(
                name, declarations, modules[name].get("functions", {})
            )
            public.append(h)
            impl.append(m)
            swift_modules[name][0] += "\n" + s
            required = set()
            if references is not None:
                interfaces = {
                    r["name"] for r in declarations if r["kind"] == 11
                }
                for entry in imports:
                    record, owner = entry[0], entry[1]
                    required.add(owner)
                    for typ in [record.get("result"), *record.get("args", [])]:
                        if typ:
                            required.update(
                                word
                                for word in re.findall(r"[A-Za-z_]\w*", typ)
                                if word in interfaces
                            )
                required &= interfaces
            h, m, s, reported, unsupported = objc_members.generate(
                name, declarations, references, required
            )
            reports[name].update(members=reported, unboundMembers=unsupported)
            public.append(h)
            impl.append(m)
            swift_modules[name][0] += "\n" + s
            h, m, s, imported, unbound = objc_imports.generate(
                name, declarations, imports
            )
            reports[name].update(
                imports=imported, unboundImports=unbound, deferredImports=deferred
            )
            structs, layouts, unbound_structs = objc_structs.generate(declarations)
            reports[name].update(records=layouts, unboundRecords=unbound_structs)
            s += "\n" + structs
            public.append(h)
            impl.append(m)
            swift_modules[name][0] += "\n" + s
        (folder / "objc-exports.json").write_text(json.dumps(reports, indent=2))
    (folder / "STBridge.h").write_text("\n".join(public))
    (folder / "module.modulemap").write_text(
        'module STBridge { header "STBridge.h" export * }\n'
    )
    (folder / "exports.m").write_text("\n".join(impl))
    (folder / "Objects.swift").write_text(
        (ROOT / "Objects.swift").read_text()
        + "\n"
        + "\n".join(
            f"public typealias {t} = STObject" for t in sorted(aliases - ANIMATIONS)
        )
        + "\n#if !ST_GRAPHICS\n"
        + "\n".join(
            f"public typealias {t} = STObject" for t in sorted(aliases & ANIMATIONS)
        )
        + "\n#endif\n"
    )
    # Compile one translation unit at a time. Never feed C++ source to
    # the Objective-C export scanner or apply -std=c++17 to ordinary C.
    for index, (unit, cpp, manual) in enumerate(separate):
        obj = folder / f"native-{index}.o"
        flags = [arg for arg in cmd if arg != "-shared"]
        if unit.suffix in (".cpp", ".cc"):
            flags = [
                arg
                for arg in flags
                if not arg.startswith(("-fobjc", "-fconstant-string-class"))
            ]
        if cpp:
            flags.append("-std=c++17")
        if manual:
            flags.append("-fno-objc-arc")
        result = subprocess.run(
            [*flags, "-c", str(unit), "-o", str(obj)],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            timeout=240,
        )
        if result.returncode:
            raise ValueError(f"{unit.name}: {result.stderr[:4400]}")
        c_files.append(str(obj))
    if needs_cpp:
        c_files.append("-lstdc++")
    cmd.extend(
        [
            *c_files,
            "exports.m",
            *[library["path"] for library in static_libraries],
            "-L" + str(prefix / "lib"),
            "-L" + str(lib),
            "-Wl,-z,defs",
            "-lgnustep-base",
            "-lobjc",
            "-ldispatch",
            "-lm",
            "-ldl",
            "-o",
            "libSTNative.so",
        ]
    )
    result = subprocess.run(
        cmd,
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr[:4400])
    return swift_modules


def fingerprints():
    return {str(f.relative_to(ROOT)): sha256(f) for f in ROOT.rglob("*") if f.is_file()}