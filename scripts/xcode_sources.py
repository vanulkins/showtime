"""Read the source membership of Xcode native targets from a pinned project."""

import json
import plistlib
import re
from pathlib import PurePosixPath


def decode(raw):
    """Parse common ASCII project.pbxproj syntax, including escaped build phase strings."""
    if raw.lstrip().startswith(("<?xml", "<plist")):
        return plistlib.loads(raw.encode())
    tokens = re.compile(
        r'\s+|//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|[{}=;(),]|[^\s{}();,="]+', re.DOTALL
    )
    items = []
    end = 0
    for match in tokens.finditer(raw):
        if match.start() != end:
            raise ValueError(f"Unknown Xcode token at {end}")
        end = match.end()
        s = match[0]
        if s.isspace() or s.startswith(("//", "/*")):
            continue
        items.append(s)
    if end != len(raw):
        raise ValueError("Incomplete Xcode project tokens")
    i = 0

    def take(match=None):
        nonlocal i
        if i >= len(items) or (match and items[i] != match):
            raise ValueError("Invalid Xcode project structure")
        value = items[i]
        i += 1
        return value

    def read(depth=0):
        if depth > 64:
            raise ValueError("Too many nested Xcode fields")
        item = take()
        if item == "{":
            result = {}
            while i < len(items) and items[i] != "}":
                name = read(depth + 1)
                if not isinstance(name, str):
                    raise TypeError("Malformed project key")
                take("=")
                result[name] = read(depth + 1)
                take(";")
            take("}")
            return result
        if item == "(":
            values = []
            while i < len(items) and items[i] != ")":
                values.append(read(depth + 1))
                if i < len(items) and items[i] == ",":
                    take()
            take(")")
            return values
        if item.startswith('"'):
            try:
                return json.loads(item)
            except json.JSONDecodeError:
                return re.sub(r"\\(.)", r"\1", item[1:-1])
        return item

    result = read()
    if i != len(items) or not isinstance(result, dict):
        raise ValueError("Invalid Xcode project")
    return result


def normalized(folder, rel):
    path = PurePosixPath(folder) / rel
    if path.is_absolute():
        return None
    parts = []
    for token in path.parts:
        if token == "..":
            if not parts:
                return None
            parts.pop()
        else:
            parts.append(token)
    return "/".join(parts)


def targets(tree, manifest, text, target_type):
    data = decode(text)
    objects = data["objects"]
    root = objects[data["rootObject"]]
    base = str(PurePosixPath(manifest).parent.parent)
    folders = {}
    paths = {}
    stack = set()

    def resolve(key, folder):
        if key in stack or len(stack) > 80:
            raise ValueError("Cyclic Xcode group")
        node = objects.get(key, {})
        prefix = node.get("sourceTree", "<group>")
        if prefix == "SOURCE_ROOT":
            folder = base
        elif prefix != "<group>":
            return
        path = normalized(folder, node.get("path", ""))
        if path is None:
            return
        if node.get("isa") in (
            "PBXGroup",
            "PBXVariantGroup",
            "PBXFileSystemSynchronizedRootGroup",
        ):
            folders[key] = path
            stack.add(key)
            for child in node.get("children", []):
                resolve(child, path)
            stack.remove(key)
        elif node.get("isa") == "PBXFileReference":
            paths[key] = path

    resolve(root["mainGroup"], base)
    for key in root.get("targets", []):
        node = objects[key]
        if node.get("isa") != "PBXNativeTarget" or "test" in node.get(
            "productType", ""
        ):
            continue
        config = objects.get(node.get("buildConfigurationList"), {})
        configurations = [objects[ref] for ref in config.get("buildConfigurations", [])]
        active = next(
            (x for x in configurations if x.get("name") == "Release"),
            next(iter(configurations), {}),
        )
        options = active.get("buildSettings", {})
        name = node["name"]
        # Xcode can keep an old productName after the target is renamed.
        # Release PRODUCT_NAME and PRODUCT_MODULE_NAME take precedence.
        product = str(options.get("PRODUCT_NAME", node.get("productName", name)))
        product = product.replace("$(TARGET_NAME)", name).replace(
            "${TARGET_NAME}", name
        )
        module = str(options.get("PRODUCT_MODULE_NAME", product))
        for setting, value in (("TARGET_NAME", name), ("PRODUCT_NAME", product)):
            for expr in (setting, setting + ":c99extidentifier"):
                module = module.replace("$(" + expr + ")", value).replace(
                    "${" + expr + "}", value
                )
        if "$" in module:
            module = name
        module = re.sub(r"\W", "_", module)
        target = target_type(f"{manifest}:{key}", module, "xcode", manifest)
        for phase in node.get("buildPhases", []):
            record = objects[phase]
            if record.get("isa") not in (
                "PBXSourcesBuildPhase",
                "PBXHeadersBuildPhase",
            ):
                continue
            for fid in record.get("files", []):
                ref = objects[fid]
                if ref.get("platformFilter", "ios") != "ios":
                    continue
                if "platformFilters" in ref and "ios" not in ref["platformFilters"]:
                    continue
                path = paths.get(ref.get("fileRef"))
                if path in tree.blobs:
                    target.files.append(path)
                else:
                    target.issues.append(f"Unresolved build phase file {fid}")
        for group in node.get("fileSystemSynchronizedGroups", []):
            if group not in folders:
                target.issues.append(f"Missing synchronized group {group}")
                continue
            prefix = folders[group] + "/"
            excluded = set()
            for item in objects[group].get("exceptions", []):
                exception = objects[item]
                if exception.get("target") == key:
                    excluded.update(exception.get("membershipExceptions", []))
            for path in tree.blobs:
                if path.startswith(prefix) and path.endswith(
                    (".swift", ".h", ".c", ".m", ".mm", ".cpp")
                ):
                    rel = path[len(prefix) :]
                    if not any(rel == e or rel.startswith(e + "/") for e in excluded):
                        target.files.append(path)
        target.files = list(dict.fromkeys(target.files))
        for dep in node.get("dependencies", []):
            ref = objects.get(dep, {})
            if "target" in ref:
                target.dependencies.append(f"{manifest}:" + ref["target"])
            else:
                target.issues.append("External target dependency " + dep)
        for product in node.get("packageProductDependencies", []):
            ref = objects[product]
            if "productName" in ref:
                target.dependencies.append(ref["productName"])
        for attr in (
            "EXCLUDED_SOURCE_FILE_NAMES",
            "INCLUDED_SOURCE_FILE_NAMES",
            "SWIFT_ACTIVE_COMPILATION_CONDITIONS",
        ):
            if options.get(attr):
                target.issues.append("Review " + attr + " in build settings")
        yield target
