"""Resolve source targets and asset catalogs at one Git revision, without executing build scripts."""

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, urlunsplit

import swift_sources
from repo_ui import Checkout, git

FRAMEWORKS = frozenset(
    {
        "Foundation",
        "FoundationNetworking",
        "Swift",
        "Dispatch",
        "Glibc",
        "Darwin",
        "CoreFoundation",
        "UIKit",
        "SwiftUI",
        "AsyncDisplayKit",
        "CoreText",
        "CoreImage",
        "CoreGraphics",
        "QuartzCore",
        "ObjectiveC",
        "AVFoundation",
        "CoreMedia",
        "ImageIO",
        "UniformTypeIdentifiers",
        "Accelerate",
        "CoreHaptics",
        "AudioToolbox",
    }
)
SUFFIXES = (".swift", ".m", ".mm", ".c", ".cc", ".cpp", ".h", ".hpp")
MODULE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*\Z")


def safe_origin(root):
    url = git(root, "remote", "get-url", "origin").strip()
    if url.startswith("git@"):
        url = re.sub(r"^git@([^:]+):", r"https://\1/", url)
    if "://" in url:
        info = urlsplit(url)
        if info.hostname is None:
            raise ValueError("Provide --repository for this remote")
        server = info.hostname + (":" + str(info.port) if info.port else "")
        url = urlunsplit((info.scheme, server, info.path, "", ""))
    if not url.startswith(("https://", "ssh://")):
        raise ValueError("Provide --repository for a local checkout")
    return url


def join(root, name):
    return str(PurePosixPath(root) / name)


def dirname(path):
    return str(PurePosixPath(path).parent)


class Tree:
    """Load blobs by object ID. User edits and symlinks are never evaluated."""

    def __init__(self, repo):
        self.repo = repo
        raw = subprocess.check_output(
            ["git", "-C", str(repo.root), "ls-tree", "-r", "-z", repo.revision]
        )
        self.blobs = {}
        self.files = defaultdict(list)
        for record in raw.split(b"\0"):
            if not record:
                continue
            identity, name = record.split(b"\t", 1)
            mode, kind, oid = identity.split()
            if kind != b"blob" or mode not in (b"100644", b"100755"):
                continue
            p = name.decode("utf-8")
            self.blobs[p] = oid.decode()
        self.build_roots = {
            dirname(p)
            for p in self.blobs
            if p.rsplit("/", 1)[-1] in ("BUILD", "BUILD.bazel")
        }
        for path in self.blobs:
            if not path.endswith(SUFFIXES):
                continue
            root = dirname(path)
            while root != "." and root not in self.build_roots:
                root = dirname(root)
            if root in self.build_roots:
                self.files[root].append(path)

    def read(self, paths, limit=4 * 1024 * 1024):
        paths = list(dict.fromkeys(paths))
        for start in range(0, len(paths), 80):
            batch = paths[start : start + 80]
            ids = [self.blobs[p] for p in batch]
            arg = ("\n".join(ids) + "\n").encode()
            cmd = ["git", "-C", str(self.repo.root), "cat-file"]
            stats = subprocess.check_output(
                [*cmd, "--batch-check"], input=arg
            ).splitlines()
            if len(stats) != len(batch):
                raise ValueError("Incomplete source batch")
            for index, path in enumerate(batch):
                stat = stats[index]
                values = stat.split()
                if len(values) != 3 or values[1] != b"blob" or int(values[2]) > limit:
                    raise ValueError(f"Missing or oversized pinned source {path}")
            if sum(int(line.split()[-1]) for line in stats) > 24 * 1024 * 1024:
                for path in batch:
                    yield from self.read([path], limit)
                continue
            data = subprocess.check_output([*cmd, "--batch"], input=arg)
            offset = 0
            for index, path in enumerate(batch):
                oid = ids[index]
                end = data.index(b"\n", offset)
                got, kind, size = data[offset:end].split()
                if got.decode() != oid or kind != b"blob":
                    raise ValueError(f"Wrong object for {path}")
                offset = end + 1 + int(size)
                yield path, data[end + 1 : offset].decode("utf-8-sig")
                offset += 1


@dataclass
class Target:
    label: str
    module: str
    kind: str
    manifest: str
    files: list = field(default_factory=list)
    dependencies: list = field(default_factory=list)
    includes: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    manual_memory: bool = False


@lru_cache(maxsize=2048)
def glob_pattern(pattern):
    """Match Bazel ** across directories. A single * never crosses a slash."""
    parts = []
    for token in re.findall(r"\*\*/|\*\*|\*|\?|.", pattern):
        parts.append(
            {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(
                token, re.escape(token)
            )
        )
    return re.compile("".join(parts) + r"\Z")


def label(root, name):
    if name.startswith("@"):
        return name
    if name.startswith("//"):
        return name if ":" in name else name + ":" + name.split("/")[-1]
    return "//" + ("" if root == "." else root) + ":" + name.lstrip(":")


class BuildReader:
    """Interpret only literals, local variables, list additions and source globs."""

    def __init__(self, tree, manifest):
        self.tree = tree
        self.manifest = manifest
        self.root = dirname(manifest)
        self.variables = {}
        self.issues = []
        self.prefix = "" if self.root == "." else self.root + "/"
        self.local = [p[len(self.prefix) :] for p in self.tree.files[self.root]]

    def value(self, x, visited=()):
        if x is None:
            return []
        if isinstance(x, ast.Constant) and isinstance(x.value, str):
            return [x.value]
        # Fixed generated source lists. Resolve filenames only, never
        # execute the manifest, a generator, or arbitrary format strings.
        if isinstance(x, ast.ListComp) and len(x.generators) == 1:
            loop = x.generators[0]
            expr, seq = x.elt, loop.iter
            if (
                not loop.ifs
                and not loop.is_async
                and isinstance(loop.target, ast.Name)
                and isinstance(seq, ast.Call)
                and isinstance(seq.func, ast.Name)
                and seq.func.id == "range"
                and len(seq.args) == 1
                and not seq.keywords
                and isinstance(expr, ast.BinOp)
                and isinstance(expr.op, ast.Mod)
                and isinstance(expr.right, ast.Name)
                and expr.right.id == loop.target.id
                and isinstance(expr.left, ast.Constant)
                and isinstance(expr.left.value, str)
                and re.fullmatch(r"[^%]{0,256}%d[^%]{0,256}", expr.left.value)
            ):
                limit = seq.args[0]
                if isinstance(limit, ast.Name):
                    limit = self.variables.get(limit.id)
                if (
                    isinstance(limit, ast.Constant)
                    and type(limit.value) is int
                    and 0 <= limit.value <= 4096
                ):
                    return [expr.left.value % i for i in range(limit.value)]
        if isinstance(x, (ast.Tuple, ast.List)):
            return [item for arg in x.elts for item in self.value(arg, visited)]
        if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Add):
            return self.value(x.left, visited) + self.value(x.right, visited)
        if isinstance(x, ast.Name) and x.id in self.variables and x.id not in visited:
            return self.value(self.variables[x.id], (*visited, x.id))
        if (
            isinstance(x, ast.Call)
            and isinstance(x.func, ast.Name)
            and x.func.id == "glob"
        ):
            kw = {k.arg: k.value for k in x.keywords}
            patterns = self.value(x.args[0] if x.args else kw.get("include"), visited)
            excluded = self.value(
                x.args[1] if len(x.args) > 1 else kw.get("exclude"), visited
            )
            return [
                p
                for p in self.local
                if any(glob_pattern(g).fullmatch(p) for g in patterns)
                and not any(glob_pattern(g).fullmatch(p) for g in excluded)
            ]
        self.issues.append(f"Unresolved build expression on line {x.lineno}")
        return []

    def targets(self, source):
        for statement in ast.parse(source, filename=self.manifest).body:
            if isinstance(statement, ast.Assign) and isinstance(
                statement.targets[0], ast.Name
            ):
                self.variables[statement.targets[0].id] = statement.value
                continue
            if not isinstance(statement, ast.Expr) or not isinstance(
                statement.value, ast.Call
            ):
                continue
            call = statement.value
            if not isinstance(call.func, ast.Name):
                continue
            kind = call.func.id
            if kind not in {
                "swift_library",
                "swift_binary",
                "objc_library",
                "cc_library",
                "filegroup",
                "alias",
                "ios_application",
            }:
                continue
            kw = {k.arg: k.value for k in call.keywords}
            if isinstance(kw.get("testonly"), ast.Constant) and kw["testonly"].value:
                continue
            self.issues = []
            names = self.value(kw.get("name"))
            if len(names) != 1:
                continue
            name = names[0]
            module = (self.value(kw.get("module_name")) or [name.replace("-", "_")])[0]
            target = Target(label(self.root, name), module, kind, self.manifest)
            if kind == "objc_library" and isinstance(
                kw.get("copts"), (ast.List, ast.Tuple)
            ):
                for option in kw["copts"].elts:
                    if isinstance(option, ast.Constant) and option.value in (
                        "-fno-objc-arc",
                        "-fobjc-arc",
                    ):
                        target.manual_memory = option.value == "-fno-objc-arc"
            for attr in ("srcs", "hdrs", "textual_hdrs"):
                for path in self.value(kw.get(attr)):
                    full = join(self.root, path)
                    if full in self.tree.blobs:
                        if full.endswith(SUFFIXES):
                            target.files.append(full)
                    elif path.endswith(SUFFIXES) and not path.startswith(
                        ("//", ":", "@")
                    ):
                        self.issues.append("Missing source " + full)
                    else:
                        target.dependencies.append(label(self.root, path))
            for attr in ("deps", "private_deps", "implementation_deps", "actual"):
                target.dependencies += [
                    label(self.root, d) for d in self.value(kw.get(attr))
                ]
            target.includes = [
                join(self.root, d) for d in self.value(kw.get("includes"))
            ]
            target.files = list(dict.fromkeys(target.files))
            target.dependencies = list(dict.fromkeys(target.dependencies))
            target.issues = list(dict.fromkeys(self.issues))
            yield target


def package_targets(tree, path, source):
    """Read ordinary package targets without importing or executing Package.swift."""
    root = dirname(path)
    name = PurePosixPath(root).name or "Package"
    targets = []
    for call in swift_calls(
        source, {"target", "executableTarget", "macro", "systemLibrary"}
    ):
        title = re.search(r'\bname\s*:\s*"([\w.-]+)"', call)
        if not title:
            continue
        module = title[1]
        m = re.search(r'\bpath\s*:\s*"([^"]+)"', call)
        folder = join(root, m[1] if m else "Sources/" + module)
        dependencies = []
        dep = re.search(r"\bdependencies\s*:\s*\[(.*?)\]", call, re.DOTALL)
        if dep:
            for entry in re.finditer(
                r'(?:\.(?:product|target|byName)\s*\([^)]*?\bname\s*:\s*"([^"]+)"[^)]*\)|"([^"]+)")',
                dep[1],
            ):
                dependencies.append(entry[1] or entry[2])
        paths = [
            p for p in tree.blobs if p.startswith(folder + "/") and p.endswith(SUFFIXES)
        ]
        for attr in ("exclude", "sources"):
            m = re.search(r"\b" + attr + r"\s*:\s*\[(.*?)\]", call, re.DOTALL)
            if m:
                subset = [join(folder, x) for x in re.findall(r'"([^"]+)"', m[1])]
                paths = [
                    p
                    for p in paths
                    if any(p == q or p.startswith(q + "/") for q in subset)
                    == (attr == "sources")
                ]
        target = Target(
            f"{path}:{module}", module, "swift_package", path, paths, dependencies
        )
        if re.search(
            r"\b(?:dependencies|path|sources|exclude)\s*:\s*(?!\s*[\[\"])\w+", call
        ):
            target.issues.append("Computed package target options need review")
        targets.append(target)
    if not targets and name:
        # A manifest with no static target calls cannot be inferred safely.
        return []
    return targets


def swift_calls(source, names):
    """Balance nested delimiters while keeping string and comment contents inert."""
    token = re.compile(
        r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|[.]\s*(\w+)\s*\(|[()]', re.DOTALL
    )
    stack = []
    for item in token.finditer(source):
        if item[0] == ")":
            if stack:
                start, kind = stack.pop()
                if kind in names and not any(k in names for _, k in stack):
                    yield source[start : item.end()]
        elif item[0] == "(" or item[1]:
            stack.append((item.start(), item[1]))


class Catalog:
    def __init__(self, tree):
        self.tree = tree
        self.images = defaultdict(list)
        self.colors = defaultdict(list)
        groups = set()
        records = []
        for path, raw in tree.read(
            p for p in tree.blobs if ".xcassets/" in p and p.endswith("/Contents.json")
        ):
            folder = PurePosixPath(path).parent
            try:
                contents = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if contents.get("properties", {}).get("provides-namespace"):
                groups.add(folder)
            if folder.suffix in (".imageset", ".colorset", ".symbolset"):
                records.append((folder, contents))
        for folder, contents in records:
            name = "/".join(
                [p.name for p in reversed(folder.parents) if p in groups]
                + [folder.stem]
            )
            if folder.suffix == ".colorset":
                self.colors[name].append((folder, contents))
            else:
                self.images[name].append((folder, contents))

    def resolve(self, name, scale, style, idiom="iphone"):
        options = []
        for folder, info in self.images.get(name, []):
            for item in info.get("images", []) + info.get("symbols", []):
                filename = item.get("filename")
                device = item.get("idiom", "universal")
                if not filename or device not in (idiom, "universal"):
                    continue
                if PurePosixPath(filename).name != filename:
                    continue
                path = str(folder / filename)
                if path not in self.tree.blobs:
                    continue
                appearance = {
                    a["appearance"]: a["value"] for a in item.get("appearances", [])
                }
                if (
                    appearance.get("luminosity", style) != style
                    or appearance.get("contrast", "normal") != "normal"
                ):
                    continue
                if item.get("display-gamut", "sRGB").lower() == "p3":
                    continue
                ext = PurePosixPath(filename).suffix.lower()
                if ext not in (".png", ".jpg", ".jpeg", ".webp", ".pdf", ".svg"):
                    continue
                ratio = (
                    scale
                    if ext in (".pdf", ".svg")
                    else int(item.get("scale", "1x").rstrip("x"))
                )
                rank = (
                    "luminosity" not in appearance,
                    device != idiom,
                    abs(scale - ratio),
                    -ratio,
                )
                options.append((rank, path, ratio))
        if not options:
            return None
        options.sort()
        best = options[0]
        if len(options) > 1 and best[0] == options[1][0] and best[1] != options[1][1]:
            raise ValueError(f"Ambiguous asset {name}: choose the target catalog")
        return best[1], best[2]


class Graph:
    def __init__(self, tree, build="auto"):
        self.tree = tree
        self.targets = {}
        self.modules = defaultdict(list)
        self.owners = defaultdict(list)
        self.warnings = []
        self.build = build
        selected = []
        if build in ("auto", "bazel"):
            selected += [
                p
                for p in tree.blobs
                if p.rsplit("/", 1)[-1] in ("BUILD.bazel", "BUILD")
                and (p.endswith(".bazel") or p + ".bazel" not in tree.blobs)
            ]
        if build in ("auto", "swiftpm"):
            selected += [
                p for p in tree.blobs if p.rsplit("/", 1)[-1] == "Package.swift"
            ]
        if build in ("auto", "xcode"):
            selected += [
                p for p in tree.blobs if p.endswith(".xcodeproj/project.pbxproj")
            ]
        for path, source in tree.read(selected):
            if path.endswith(".pbxproj"):
                import xcode_sources

                try:
                    for node in xcode_sources.targets(tree, path, source, Target):
                        self.add(node)
                except (KeyError, ValueError, TypeError) as exc:
                    self.warnings.append(f"{path}: {type(exc).__name__}")
            elif path.endswith("Package.swift"):
                for node in package_targets(tree, path, source):
                    self.add(node)
            else:
                try:
                    for node in BuildReader(tree, path).targets(source):
                        self.add(node)
                except (SyntaxError, RecursionError) as exc:
                    self.warnings.append(f"{path}: {type(exc).__name__}")
        self.preference = (
            "swift_library",
            "swift_binary",
            "objc_library",
            "cc_library",
            "swift_package",
            "xcode",
        )

    def add(self, node):
        if node.label in self.targets:
            return
        self.targets[node.label] = node
        self.modules[node.module].append(node.label)
        for path in node.files:
            self.owners[path].append(node.label)

    def choose(self, item, parent=None):
        if item in self.targets:
            return item
        names = self.owners.get(item, []) or self.modules.get(item, [])
        if not names and item.startswith("//"):
            return None
        if not names:
            return None
        if parent:
            same = [
                key for key in names if self.targets[key].manifest == parent.manifest
            ]
            if same:
                names = same
        if len(names) > 1:
            for kind in self.preference:
                matches = [key for key in names if self.targets[key].kind == kind]
                if matches:
                    names = matches
                    break
        if len(names) != 1:
            raise ValueError(
                "Ambiguous target " + item + " (" + ", ".join(names[:5]) + ")"
            )
        return names[0]

    def closure(self, entries):
        roots = []
        for item in entries:
            key = self.choose(item)
            if key is None:
                raise ValueError(f"No source target owns {item} in this revision")
            roots.append(key)
        ordered = []
        active = set()
        visited = set()
        ports = set()
        issues = []

        def visit(key):
            if key in visited:
                return
            if key in active:
                issues.append("Dependency cycle at " + key)
                return
            node = self.targets[key]
            if node.module in FRAMEWORKS and key not in roots:
                ports.add(node.module)
                return
            active.add(key)
            issues.extend(f"{key}: {e}" for e in node.issues)
            for d in node.dependencies:
                dep = self.choose(d, node)
                if dep is not None:
                    visit(dep)
                elif d in FRAMEWORKS:
                    ports.add(d)
                else:
                    issues.append(f"{key}: unresolved dependency {d}")
            active.remove(key)
            visited.add(key)
            ordered.append(node)

        for key in roots:
            visit(key)
        return roots, ordered, sorted(ports), issues


def objc_sources(node):
    """Keep actual headers in their original include roots."""
    includes = node.includes or [dirname(node.manifest)]
    files = [
        f
        for f in node.files
        if f.endswith((".m", ".h", ".c", ".mm", ".hpp", ".cpp", ".cc"))
    ]
    imports = []
    for path in files:
        if not path.endswith(".h"):
            continue
        for folder in includes:
            try:
                rel = PurePosixPath(path).relative_to(folder)
            except ValueError:
                continue
            if rel.parts[0] == node.module or rel.stem == node.module:
                imports.append(str(rel))
                break
    return {
        "files": files,
        **({"arc": False} if node.manual_memory else {}),
        "include": includes,
        "imports": imports,
        "imageInitializers": True,
        "autoExport": True,
    }


def inspect_swift(tree, files, slices=None):
    """Walk Swift statements for literal images and imports, without evaluating them."""
    if not files:
        return {}, []
    sources = {}
    imports = set()
    swift = shutil.which("swift") or str(
        Path.home() / ".local/opt/showtime-swift/bin/swift"
    )
    with tempfile.TemporaryDirectory() as work:
        binary = swift_sources.build(swift, Path(work), os.environ)
        for start in range(0, len(files), 20):
            pairs = list(tree.read(files[start : start + 20], limit=16 * 1024 * 1024))
            if slices:
                import swift_focus

                pairs = [
                    (p, swift_focus.apply(p, src, slices.get(p))) for p, src in pairs
                ]
            info = swift_sources.inspect(binary, [s for _, s in pairs], os.environ)
            for index, (p, _) in enumerate(pairs):
                item = info[index]
                sources[p] = item
                imports.update(item["modules"])
    return sources, sorted(imports)


def plan(
    repo,
    entries,
    viewport=(393, 852),
    scale=3,
    style="light",
    images=(),
    build="auto",
    inspect="entry",
    focus=(),
    complete=(),
    inputs=(),
    resources=(),
    host_file=None,
):
    import swift_bundle

    tree = Tree(repo)
    graph = Graph(tree, build)
    roots, ordered, frameworks, issues = graph.closure(entries)
    native = {}
    libraries = {}
    seen = {}
    origin = {}
    for node in ordered:
        if node.kind in ("filegroup", "alias", "ios_application"):
            if node.files:
                issues.append(node.label + ": review file group membership")
            continue
        if not MODULE.fullmatch(node.module):
            issues.append(node.label + ": invalid Swift module name")
            continue
        if node.module in seen:
            issues.append(
                f"Conflicting owners of {node.module}: {seen[node.module]} and {node.label}"
            )
            continue
        seen[node.module] = node.label
        origin[node.manifest] = tree.blobs[node.manifest]
        paths = [p for p in node.files if p.endswith(".swift")]
        cfiles = [p for p in node.files if not p.endswith(".swift")]
        if paths:
            libraries[node.module] = paths
        if cfiles:
            native[node.module] = objc_sources(node)
            if paths:
                issues.append(
                    node.label + ": mixed-language target needs a module boundary"
                )
        if not paths and not cfiles:
            issues.append(node.label + ": no sources resolved")
    slices = {}
    selection = None
    if inputs and not focus:
        raise ValueError(
            "Select entry declarations with --focus before narrowing inputs"
        )
    if focus:
        import swift_focus

        libraries, native, slices, selection = swift_focus.reduce_graph(
            tree,
            graph,
            roots,
            entries,
            libraries,
            native,
            focus,
            complete,
            FRAMEWORKS,
            inputs,
        )
        selected_names = set(libraries) | set(native)
        selected_labels = {seen[name] for name in selected_names}
        selection["graphIssues"] = issues
        issues = [
            v for v in issues if any(v.startswith(key + ":") for key in selected_labels)
        ]
    inspect_files = []
    if inspect == "all":
        inspect_files = [p for paths in libraries.values() for p in paths]
    elif inspect == "entry":
        inspect_files = [p for p in entries if p.endswith(".swift") and p in tree.blobs]
        if not inspect_files:
            inspect_files = [
                p
                for key in roots
                for p in graph.targets[key].files
                if p.endswith(".swift")
            ]
    if focus:
        selected_paths = {path for files in libraries.values() for path in files}
        inspect_files = [p for p in inspect_files if p in selected_paths]
    scanned, imports = inspect_swift(tree, inspect_files, slices)
    art_names = set(images)
    for path, item in scanned.items():
        art_names.update(item["resources"])
        issues.extend(f"{path}: {issue}" for issue in item["issues"])
    unresolved_imports = sorted(
        set(imports) - FRAMEWORKS - set(libraries) - set(native)
    )
    issues.extend("Unresolved Swift import " + name for name in unresolved_imports)
    assets = {}
    ratios = {}
    inferred = set()
    if slices and inspect != "none":
        import swift_imports

        inferred = swift_imports.image_candidates(tree, slices)
    if art_names or inferred:
        catalog = Catalog(tree)
        art_names.update(inferred.intersection(catalog.images))
        for name in sorted(art_names):
            try:
                lookup = name
                if name not in catalog.images and name.lower().endswith(
                    (".png", ".jpg", ".jpeg")
                ):
                    lookup = name.rsplit(".", 1)[0]
                resolved = catalog.resolve(
                    lookup, scale, style, "ipad" if min(viewport) >= 768 else "iphone"
                )
            except ValueError as exc:
                issues.append(str(exc))
                continue
            if resolved:
                assets[name], ratios[name] = resolved
            elif name in images:
                issues.append(f"No compatible source image for {name}")
            elif name not in catalog.colors:
                issues.append(f"Unresolved literal resource {name}")
    if host_file:
        owners = [name for name, paths in libraries.items() if host_file in paths]
        if len(owners) != 1 or owners[0] not in {
            graph.targets[key].module for key in roots
        }:
            raise ValueError(
                "--host-file must select a Swift source in one of the selected entry targets"
            )
    return {
        **({"hostFile": host_file} if host_file else {}),
        "app": graph.targets[roots[0]].module,
        "repository": repo.repository,
        "revision": repo.revision,
        "viewport": list(viewport),
        "scale": scale,
        "graphics": True,
        "lowerControls": True,
        "sources": [],
        "libraries": libraries,
        "objectiveC": native,
        **({"slices": slices, "selection": selection} if selection else {}),
        "assets": assets,
        "resources": swift_bundle.parse(resources, tree),
        "assetScales": ratios,
        "appearance": style,
        "resolution": {
            "targets": roots,
            "links": seen,
            "manifestBlobs": origin,
            "frameworks": frameworks,
            "inspected": inspect_files,
            "imports": imports,
            "unresolved": list(dict.fromkeys(issues)),
            "manifestWarnings": graph.warnings,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--entry", action="append", required=True)
    parser.add_argument(
        "--revision", help="Git SHA, defaults to the current checkout HEAD"
    )
    parser.add_argument("--repository")
    parser.add_argument(
        "--build", choices=("auto", "swiftpm", "bazel", "xcode"), default="auto"
    )
    parser.add_argument("--inspect", choices=("none", "entry", "all"), default="entry")
    parser.add_argument(
        "--focus",
        action="append",
        nargs="?",
        const="*",
        default=[],
        help="Compile a named declaration and its dependencies, or the entry file when omitted",
    )
    parser.add_argument(
        "--input",
        action="append",
        default=[],
        help="Narrow a value factory: Module.Record=factory[:field,field]",
    )
    parser.add_argument(
        "--complete",
        action="append",
        default=[],
        help="Keep a reachable Swift library and its dependencies whole",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        help="Private directory for parsed declarations and compiled libraries",
    )
    parser.add_argument(
        "--host-file",
        help="Compile the driver in the lexical scope of a private entry declaration",
    )
    parser.add_argument(
        "--resource",
        action="append",
        default=[],
        help="Copy [bundle-name=]repository/path from Git into both Foundation bundles",
    )
    parser.add_argument("--asset", action="append", default=[])
    parser.add_argument("--appearance", choices=("light", "dark"), default="light")
    parser.add_argument("--viewport", type=int, nargs=2, default=(393, 852))
    parser.add_argument("--scale", type=int, choices=(1, 2, 3, 4), default=3)
    args = parser.parse_args()
    if args.cache:
        os.environ["SHOWTIME_SWIFT_CACHE"] = str(args.cache.expanduser().resolve())
    try:
        if args.out.exists():
            raise ValueError("Choose a new plan path")
        origin = args.repository or safe_origin(args.checkout)
        sha = args.revision or git(args.checkout, "rev-parse", "HEAD").strip()
        repo = Checkout(args.checkout, origin, sha)
        data = plan(
            repo,
            args.entry,
            args.viewport,
            args.scale,
            args.appearance,
            args.asset,
            args.build,
            args.inspect,
            args.focus,
            args.complete,
            args.input,
            args.resource,
            args.host_file,
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(
            json.dumps(
                {
                    "plan": str(args.out),
                    "revision": repo.revision,
                    "swift": len(data["libraries"]),
                    "native": len(data["objectiveC"]),
                    "assets": len(data["assets"]),
                    **(
                        {
                            "selectedFiles": data["selection"]["selectedFiles"],
                            "allFiles": data["selection"]["allFiles"],
                        }
                        if args.focus
                        else {}
                    ),
                    "unresolved": len(data["resolution"]["unresolved"]),
                }
            )
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Swift plan: {exc}\n")


if __name__ == "__main__":
    main()
