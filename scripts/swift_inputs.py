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
        props = set(item["fields"])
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
        "properties": sorted(props),
        "files": outputs,
    }
