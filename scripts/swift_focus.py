"""Compute source slices from parsed declarations without inventing method bodies.

The compiler remains responsible for overload resolution. Unreferenced imports
can be omitted only after following uses through the owning target. The output
references byte ranges in pinned Git blobs, never arbitrary generated Swift.
"""

import hashlib
import json
import os
import re
import shutil
import tempfile
import zlib
from collections import defaultdict
from pathlib import Path

import swift_imports
import swift_inputs
import swift_sources
from swift_build import cache_root, signature

# A quick *candidate* index avoids parsing unrelated targets. Every selected
# declaration (including extensions) must then be confirmed by SwiftSyntax.
DECL = re.compile(
    r"(?m)^[ \t]*(?:(?:@[\w.]+(?:\([^\n]*?\))?|(?:public|private|fileprivate|internal|open|package|indirect|final|dynamic|nonisolated|class|static|required|override|mutating|prefix|postfix|infix))\s+)*(class|struct|protocol|enum|actor|typealias|extension|func|let|var|macro)\s+([\w.<>]+|[^\s(]+)"
)
EXPORTED = re.compile(r"(?m)^\s*@_exported\s+import\s+(\w+)")
IDENT = re.compile(r"^[A-Za-z_]\w*$")


def apply(path, source, recipe):
    if recipe is None:
        return source
    data = source.encode()
    if hashlib.sha256(data).hexdigest() != recipe["sha256"]:
        raise ValueError(f"Stale declaration selection for {path}")
    end = 0
    kept = []
    for a, b in recipe["keep"]:
        if not (
            isinstance(a, int) and isinstance(b, int) and end <= a < b <= len(data)
        ):
            raise ValueError(f"Invalid source range for {path}")
        # Preserve source line numbers for diagnostics, #line and #fileID.
        kept.append(b"\n" * data.count(b"\n", end, a))
        kept.append(data[a:b])
        end = b
    return b"".join(kept).decode()


class Reader:
    def __init__(self, tree, folder):
        self.tree = tree
        swift = shutil.which("swift") or str(
            Path.home() / ".local/opt/showtime-swift/bin/swift"
        )
        self.binary = swift_sources.build(swift, folder, os.environ)
        root = cache_root()
        self.cache = None
        if root:
            version = signature(
                swift_sources.reader_source(),
                swift_sources.run([swift, "--version"], folder, os.environ),
            )
            self.cache = root / "index" / version
            self.cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.parsed = 0
        self.hits = 0

    def files(self, paths):
        pending = []
        for path in paths:
            digest = self.tree.blobs[path]
            if self.cache and (self.cache / digest).is_file():
                try:
                    record = json.loads(
                        zlib.decompress((self.cache / digest).read_bytes())
                    )
                    self.hits += 1
                    yield path, record
                    continue
                except (ValueError, zlib.error):
                    pass
            pending.append(path)
        for start in range(0, len(pending), 24):
            pairs = list(
                self.tree.read(pending[start : start + 24], limit=16 * 1024 * 1024)
            )
            info = swift_sources.inspect(
                self.binary, [s for _, s in pairs], os.environ, index=True
            )
            for (p, src), record in zip(pairs, info):
                self.parsed += 1
                record["sha256"] = hashlib.sha256(src.encode()).hexdigest()
                # Whole sources are read again from Git. Never run code from the index.
                for entry in record["declarations"]:
                    if entry["kind"] != "ifConfigDecl":
                        entry.pop("references", None)
                record.pop("changes", None)
                if self.cache:
                    with tempfile.NamedTemporaryFile(
                        dir=self.cache, delete=False
                    ) as out:
                        out.write(
                            zlib.compress(
                                json.dumps(record, ensure_ascii=False).encode(), 1
                            )
                        )
                    os.replace(out.name, self.cache / self.tree.blobs[p])
                yield p, record


def matches_initializer(receiver,signatures,calls):
    """Match actual labels. Empty/default arguments and trailing closures
    are resolved conservatively. Swift performs the final overload choice.
    """
    for call in calls:
        if not call.startswith("@init:"):continue
        _,target,labels=call.split(":",2)
        if target not in ("*",receiver):continue
        supplied=labels.split(",") if labels else []
        for parameters in signatures:
            i=0
            for param in parameters:
                if i<len(supplied) and supplied[i] in ("*",param.removesuffix("?")):
                    i+=1
                elif not param.endswith("?"):break
            else:
                if i==len(supplied):return True
    return False


class Unit:
    def __init__(self, files, reader):
        self.candidates = defaultdict(set)
        self.exports = set()
        self.records = {}
        self.symbols = defaultdict(list)
        self.methods = defaultdict(list)
        self.extended = defaultdict(list)
        self.serialization = set()
        self.reader = reader
        self.files = files
        self.loaded = False
        self.cuts = defaultdict(list)
        self.projections = {}

    def mask(self, path, body):
        data = bytearray(body.encode())
        for start, end in self.cuts[path]:
            data[start:end] = re.sub(rb"[^\r\n]", b" ", data[start:end])
        return data.decode()

    def scan(self):
        if self.loaded:
            return
        self.loaded = True
        for path, body in self.reader.tree.read(self.files, limit=16 * 1024 * 1024):
            self.exports.update(EXPORTED.findall(body))
            for match in DECL.finditer(body):
                name = match[2].split("<")[0].split(".")[-1]
                self.candidates[name].add(path)
            # Semicolon-separated declarations can define multiple symbols per line.
            if ";" in body:
                for name in re.findall(
                    r";\s*(?:\w+\s+)*(?:class|struct|func|let|var|enum|typealias)\s+(\w+)",
                    body,
                ):
                    self.candidates[name].add(path)

    def index(self, paths):
        pending = sorted(set(paths) - self.records.keys())
        projected = [(p, self.projections[p]) for p in pending if p in self.projections]
        pending = [p for p in pending if p not in self.projections]
        from itertools import chain

        for path, item in chain(projected, self.reader.files(pending)):
            self.records[path] = item
            for index, decl in enumerate(item["declarations"]):
                loc = path, index
                names = decl["names"]
                if decl["kind"] == "extensionDecl":
                    base = names[0].split("<")[0].split(".")[-1]
                    self.extended[base].append(loc)
                    if (
                        decl["conformance"]
                        and {"Codable", "Encodable", "Decodable"}.intersection(
                            decl["lookups"]
                        )
                        and set(names[1:]) <= {"init", "encode", "CodingKeys"}
                    ):
                        self.serialization.add(loc)
                    for name in names[1:]:
                        self.methods[name].append(loc)
                else:
                    for name in names:
                        self.symbols[name].append(loc)

    def choose(self, requested, fields, roots=(), explicit=(), all_files=False):
        self.scan()
        # Seed named entry points, or every declaration in an entry file.
        pending = set(roots)
        for name in explicit:
            pending.update(self.candidates.get(name, ()))
        if all_files or (explicit and not pending):
            pending.update(self.files)
        self.index(pending)
        picks = set()
        direct = set(requested)
        members = set(fields)
        scoped = defaultdict(set)
        active = set()
        for path in roots:
            picks.update(
                (path, i) for i in range(len(self.records[path]["declarations"]))
            )
        for name in explicit:
            for loc in self.symbols.get(name, ()):
                if not roots or loc[0] in roots:
                    picks.add(loc)
            if not any(name in self.record(loc)["names"] for loc in picks):
                raise ValueError(
                    f"No top-level declaration named {name} in the selected entry"
                )
        if all_files:
            picks.update(
                (p, i)
                for p, r in self.records.items()
                for i in range(len(r["declarations"]))
            )
        if not explicit and not roots and not all_files:
            pending = set()
            for name in direct:
                pending.update(self.candidates.get(name, ()))
            self.index(pending)

        def accessible(loc):
            entry = self.record(loc)
            if entry["kind"] == "extensionDecl":
                receiver = entry["names"][0].split("<")[0]
                if "." in receiver and receiver.split(".")[0] not in direct:
                    return False
                exposes=members.intersection(entry["names"][1:])-{"init"}
                if not exposes:
                    conforms=entry["conformance"] and (
                        receiver in self.symbols
                        or bool(set(entry.get("conformances",())) & direct)
                    )
                    if not conforms and not matches_initializer(
                        receiver,entry.get("initializers",[]),members
                    ):
                        return False
            if loc in self.serialization and not (
                {"encode", "decode", "encodeIfPresent", "decodeIfPresent"} & members
                or {"Codable", "Encodable", "Decodable"} & direct
            ):
                return False
            return not self.record(loc)["privateToFile"] or loc[0] in active

        while True:
            for path, i in sorted(picks):
                entry = self.record((path, i))
                if (path, i) in scoped[path]:
                    continue
                scoped[path].add((path, i))
                active.add(path)
                direct.update(entry["lookups"])
                members.update(entry["fields"])
                if entry["kind"] != "extensionDecl":
                    direct.update(entry["names"])
            candidates = set()
            for name in direct:
                candidates.update(self.candidates.get(name, ()))
            self.index(candidates)
            extra = set()
            for name in direct:
                for loc in self.symbols.get(name, ()):
                    if accessible(loc):
                        extra.add(loc)
                for loc in self.extended.get(name, ()):
                    ext = self.record(loc)
                    if accessible(loc) and (
                        ext["conformance"]
                        or "init" in ext["names"]
                        or members.intersection(ext["names"][1:])
                    ):
                        extra.add(loc)
            for name in members:
                for loc in self.methods.get(name, ()):
                    if (
                        accessible(loc)
                        and self.record(loc)["names"][0].split(".")[-1] in direct
                    ):
                        extra.add(loc)
            # Keep full compiler directives for every retained file.
            for path in active:
                for index, d in enumerate(self.records[path]["declarations"]):
                    if d["kind"] in (
                        "ifConfigDecl",
                        "operatorDecl",
                        "precedenceGroupDecl",
                    ):
                        extra.add((path, index))
            if extra <= picks:
                break
            picks.update(extra)
        return picks

    def record(self, loc):
        return self.records[loc[0]]["declarations"][loc[1]]


def reduce_graph(
    tree,
    graph,
    roots,
    entries,
    libraries,
    native,
    focus,
    complete,
    frameworks,
    inputs=(),
):
    projections = swift_inputs.parse(inputs)
    applied = []
    namespaces=[]
    original_files = sum(map(len, libraries.values()))
    whole = set(complete)
    wanted = defaultdict(set)
    fields = defaultdict(set)
    names = defaultdict(set)
    entryfiles = defaultdict(set)
    locations = defaultdict(set)
    modules = {graph.targets[r].module for r in roots}
    for path in entries:
        if path.endswith(".swift"):
            for name in modules:
                if path in libraries.get(name, ()):
                    entryfiles[name].add(path)
    for symbol in focus:
        if symbol == "*":
            continue
        if "." in symbol:
            module, symbol = symbol.split(".", 1)
        elif len(modules) == 1:
            module = next(iter(modules))
        else:
            raise ValueError(
                "Qualify symbols as Module.Name when selecting several modules"
            )
        if module not in libraries:
            raise ValueError(f"No Swift source target {module}")
        names[module].add(symbol)
        modules.add(module)
    if whole - libraries.keys():
        raise ValueError(
            "Unknown full Swift target: " + ", ".join(sorted(whole - libraries.keys()))
        )
    with tempfile.TemporaryDirectory() as work:
        reader = Reader(tree, Path(work))
        units = {}
        selected = {}
        imported = defaultdict(set)
        native_names = set()
        headers=swift_imports.NativeHeaders(tree,native)
        for module, files in reversed(list(libraries.items())):
            if module not in modules and module not in wanted:
                continue
            u = Unit(files, reader)
            units[module] = u
            rootfiles = entryfiles[module] if not names[module] else ()
            include_all = module in whole or (
                module in modules and not (rootfiles or names[module])
            )
            if include_all:
                # A fully selected library is a compilation boundary. Keep each of its actual dependency targets.
                selected[module] = list(files)
                for p, body in tree.read(files, limit=16 * 1024 * 1024):
                    imports = re.findall(r"(?m)^[ \t]*(?:@\w+\s+)*import\s+(\w+)", body)
                    for dep in imports:
                        imported[module].add(dep)
                        if dep in libraries:
                            whole.add(dep)
                            wanted[dep].add(module)
                        if dep in native:
                            native_names.add(dep)
                continue
            for request in projections.pop(module, []):
                info = swift_inputs.project(u, request, fields[module])
                applied.append({"module": module, **info})
                wanted[module].update((info["type"], info["factory"]))
            if not names[module] and not rootfiles:
                scoped=swift_inputs.narrow_scopes(u,wanted[module],fields[module])
                namespaces.extend({"module":module,**scope} for scope in scoped)
            picks = u.choose(
                wanted[module], fields[module], roots=rootfiles, explicit=names[module]
            )
            if not picks:
                for dep in u.exports:
                    if dep in libraries:
                        wanted[dep].update(wanted[module])
                        fields[dep].update(fields[module])
                if module in modules:
                    raise ValueError(f"No declarations selected in {module}")
                continue
            for path, index in sorted(picks):
                record = u.record((path, index))
                locations[path].add(index)
                for dep in u.records[path]["modules"]:
                    imported[module].add(dep)
                    if dep in libraries and dep != module:
                        wanted[dep].update(record["lookups"])
                        fields[dep].update(record["fields"])
                    elif dep in native and dep not in native_names:
                        headers.names[dep].update(record["lookups"])
                        headers.fields[dep].update(record["fields"])
            selected[module] = [p for p in files if p in locations]
        if projections:
            raise ValueError(
                "Inputs need a selected partial module: "
                + ", ".join(sorted(projections))
            )

        for dep in headers.names:
            if headers.used(dep):native_names.add(dep)
        # Include transitive native dependencies. A category may be installed by +load.
        def add_native(key):
            node = graph.targets[key]
            if node.module in native:
                native_names.add(node.module)
            for label in node.dependencies:
                child = graph.choose(label, node)
                if (
                    child
                    and graph.targets[child].module in native
                    and graph.targets[child].module not in native_names
                ):
                    add_native(child)

        for key, node in graph.targets.items():
            if node.module in native_names:
                add_native(key)
        recipes = {}
        active = set(selected) | native_names | set(frameworks)
        inactive=set()
        for module, files in selected.items():
            if module in whole:
                continue
            for path in files:
                if path not in locations:
                    continue
                record = units[module].records[path]
                decls = [record["declarations"][i] for i in sorted(locations[path])]
                imports = [
                    x
                    for x in record["importSites"]
                    if x["name"] in active
                    or x["exported"]
                    or x["name"] not in libraries and x["name"] not in native
                    and any(x["name"] in d["lookups"] for d in decls)
                ]
                inactive.update(x["name"] for x in record["importSites"] if x not in imports)
                ranges = sorted([d["start"], d["end"]] for d in [*decls, *imports])
                merged = []
                for a, b in ranges:
                    if merged and a == merged[-1][1]:
                        merged[-1][1] = b
                    else:
                        merged.append([a, b])
                recipes[path] = {
                    "sha256": record["sha256"],
                    "keep": swift_inputs.subtract(merged, units[module].cuts[path]),
                    "declarations": [d["names"][0] for d in decls if d["names"]],
                }
        compact = {m: selected[m] for m in libraries if m in selected}
        bound = {n: v for n, v in native.items() if n in native_names}
        report = {
            "inputs": applied,
            "omittedImports":sorted(inactive),
            "namespaces":namespaces,
            "symbols": list(focus),
            "allFiles": original_files,
            "selectedFiles": sum(map(len, compact.values())),
            "wholeModules": sorted(whole.intersection(selected)),
            "parsedFiles": reader.parsed,
            "indexHits": reader.hits,
            "selectedDeclarations": sum(
                len(r["declarations"]) for r in recipes.values()
            ),
        }
        return compact, bound, recipes, report
