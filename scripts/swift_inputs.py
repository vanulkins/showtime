"""Narrow a reviewed value factory without copying defaults into a scene."""

import hashlib
import json
import os
import re
from collections import defaultdict

import swift_sources


def parse(requests):
    grouped = defaultdict(list)
    for request in requests:
        match = re.fullmatch(
            r"([a-zA-Z_]\w*)\.([a-zA-Z_]\w*)=([a-zA-Z_]\w*)(?::(\w+(?:,\w+)*))?",
            request,
        )
        if not match:
            raise ValueError("Expected --input Module.Record=factory[:field,field]")
        module, name, factory, fields = match.groups()
        grouped[module].append(
            (name, factory, set(fields.split(",")) if fields else None)
        )
    return grouped


def subtract(keep, removed):
    """Preserve UTF-8 positions and punctuation from the original declarations."""
    result = []
    cuts = iter(sorted(removed))
    cut = next(cuts, None)
    for start, end in keep:
        while cut and cut[0] < end:
            a, b = cut
            if a > start:
                result.append([start, a])
            start = max(start, b)
            if b > end:
                break
            cut = next(cuts, None)
        if start < end:
            result.append([start, end])
    return result


def project(unit, request, fields):
    name, factory, props = request
    # The first pass finds stored fields matching the actual consumer. Pass
    # that set to the factory rather than guessing from argument spellings.
    unit.scan()
    sources = {}
    outputs = {}
    original = None
    for target in (name, factory):
        hits = []
        candidates = sorted(unit.candidates.get(target, ()))
        for path, body in unit.reader.tree.read(candidates, limit=16 * 1024 * 1024):
            record = unit.mask(path, body)
            command = [
                str(unit.reader.binary),
                "--input",
                name,
                factory,
                ",".join(sorted(props or fields)),
            ]
            raw = swift_sources.run(
                command,
                unit.reader.binary.parent,
                os.environ,
                json.dumps(record, ensure_ascii=False) + "\n",
            )
            for item in json.loads(raw):
                if item["name"] == target:
                    hits.append((path, item))
                    sources[path] = body
        if len(hits) != 1:
            raise ValueError(f"Expected a single {target} declaration, got {len(hits)}")
        path, item = hits[0]
        if item.get("error"):
            raise ValueError(f"{path}: {item['error']}")
        if props is not None and set(item["fields"]) != props:
            raise ValueError(f"{path}: unresolved constructor fields for {target}")
        if target == name:
            original = set(item["fields"])
        props = set(item.get("arguments", item["fields"]))
        unit.cuts[path].extend(item["removed"])
        outputs[target] = path
    for path, content in sources.items():
        record = swift_sources.inspect(
            unit.reader.binary, [unit.mask(path, content)], os.environ, index=True
        )[0]
        if record["issues"]:
            raise ValueError(f"{path}: {record['issues']}")
        record["sha256"] = hashlib.sha256(content.encode()).hexdigest()
        unit.projections[path] = record
    return {
        "type": name,
        "factory": factory,
        "properties": sorted(original),
        "arguments": sorted(props),
        "files": outputs,
    }


def narrow_scopes(unit, requested, fields):
    """Retain a nested type on its own when the parent is never a value."""
    uses = defaultdict(set)
    for field in fields:
        if not field.startswith("@scope:"):
            continue
        _, name, member = field.split(":", 2)
        if name in requested and "@value:" + name not in fields:
            uses[name].add(member)
    if not uses:
        return []
    unit.scan()
    scopes = []
    for name, members in sorted(uses.items()):
        candidates = sorted(unit.candidates.get(name, ()))
        if not candidates:
            continue
        hits = []
        for path, body in unit.reader.tree.read(candidates, limit=16 * 1024 * 1024):
            command = [
                str(unit.reader.binary),
                "--namespace",
                name,
                ",".join(sorted(members)),
            ]
            raw = swift_sources.run(
                command,
                unit.reader.binary.parent,
                os.environ,
                json.dumps(unit.mask(path, body), ensure_ascii=False) + "\n",
            )
            for item in json.loads(raw):
                hits.append((path, body, item))
        if len(hits) != 1:
            continue
        path, body, item = hits[0]
        unit.cuts[path].extend(item["removed"])
        projected = swift_sources.inspect(
            unit.reader.binary, [unit.mask(path, body)], os.environ, index=True
        )[0]
        if projected["issues"]:
            if item["removed"]:
                del unit.cuts[path][-len(item["removed"]) :]
            continue
        projected["sha256"] = hashlib.sha256(body.encode()).hexdigest()
        unit.projections[path] = projected
        scopes.append({"name": name, "nested": item["fields"], "path": path})
    return scopes
