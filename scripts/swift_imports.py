"""Conservative source index for focused imports and named image assets."""

from collections import defaultdict
from functools import lru_cache
from pathlib import PurePosixPath
import re


class NativeHeaders:
    def __init__(self, tree, modules):
        self.tree = tree
        self.modules = modules
        self.names = defaultdict(set)
        self.fields = defaultdict(set)

    @lru_cache(maxsize=None)
    def index(self, module):
        keys = set()
        members = set()
        files = [p for p in self.modules[module]["files"] if p.endswith((".h", ".hpp"))]
        if not files:
            return None
        for _, raw in self.tree.read(files, limit=16 * 1024 * 1024):
            text = re.sub(r"/\*.*?\*/|//[^\n]*", " ", raw, flags=re.S)
            keys.update(re.findall(r"@(?:interface|class|protocol)\s+(\w+)", text))
            for category in re.finditer(
                r"@interface\s+\w+\s*\([^)]*\)(.*?)@end", text, re.S
            ):
                body = category[1]
                members.update(re.findall(r"\)\s*([A-Za-z_]\w*)\s*[:;]", body))
                members.update(re.findall(r"@property[^;]*?(\w+)\s*;", body))
                for label in re.findall(r"\binitWith(\w+):", body):
                    members.add(label[0].lower() + label[1:])
            # A header type's parameters are not independent exports.
            text = re.sub(
                r"@(?:interface|protocol)\b[^;]*?(?::|\().*?@end", " ", text, flags=re.S
            )
            text = re.sub(r"(?m)^\s*#(?:import|include)\b.*$", "", text)
            keys.update(
                re.findall(
                    r"\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:__attribute__\s*\(.*?\))?\s*;",
                    text,
                )
            )
            keys.update(re.findall(r"\b(?:enum|struct|union)\s+(\w+)", text))
            keys.update(re.findall(r"(?m)^\s*#define\s+(\w+)", text))
            keys.update(
                re.findall(
                    r"\b(?:typedef|extern|FOUNDATION_EXPORT|static\s+const)\b[^;{}]*?\b(\w+)\s*;",
                    text,
                )
            )
            keys.update(
                re.findall(r"\bNS_(?:ENUM|OPTIONS)\s*\([^,]*,\s*(\w+)\s*\)", text)
            )
            keys.update(re.findall(r"\}\s*(\w+)\s*;", text))
            keys.update(
                re.findall(
                    r"\b(?:__swift_name__|NS_SWIFT_NAME)\(\s*\"?(?:getter:)?(\w+)", text
                )
            )
        return keys, members

    def used(self, n):
        if n in self.names[n]:
            return True
        index = self.index(n)
        if index is None:
            return True
        exports, selectors = index
        if not exports and not selectors:
            return True
        if self.names[n] & exports or self.fields[n] & selectors:
            return True
        for name in self.fields[n]:
            if (
                name.startswith("@init:")
                and set(name.split(":", 2)[2].split(",")) & selectors
            ):
                return True
        return False


def image_candidates(tree, slices):
    # A name may be assigned to a local before being passed into a wrapper.
    # Scan retained ranges only. The catalog later resolves full namespaces.
    basenames = {
        PurePosixPath(p).parent.stem
        for p in tree.blobs
        if p.endswith((".imageset/Contents.json", ".symbolset/Contents.json"))
    }
    if not basenames:
        return set()
    names = set()
    for path, body in tree.read(list(slices), limit=16 * 1024 * 1024):
        raw = body.encode()
        for start, end in slices[path]["keep"]:
            values = re.findall(rb'"([^"\\\n]{1,192})"', raw[start:end])
            for value in values:
                key = value.decode()
                if key.rsplit("/", 1)[-1] in basenames:
                    names.add(key)
    return names
