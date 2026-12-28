"""Find implementation and asset candidates in a pinned project, without executing it."""

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import posixpath
import subprocess
import sys
from runtime_ui import probe
from repo_ui import git

EXCLUDED = re.compile(
    r"(^|/)(node_modules|pods|vendor|third[-_]?party|build|dist|fixtures?|examples?|docs?|samples?|snapshots?|__screenshots__|\.git)(/|$)",
    re.I,
)
CODE = set(
    "swift m mm h kt java dart jsx tsx js ts html htm css scss vue svelte rs xml xaml storyboard xib qml cpp cs py go rb php".split()
)
ART = set("png jpg jpeg webp svg pdf tgs lottie avif gif ico".split())
LABELS = set("strings stringsdict xcstrings po arb resx".split())
FONT = set("ttf otf woff woff2".split())


def normalize(value):
    return "".join(c for c in value.casefold() if c.isalnum())


def category(path):
    leaf = path.rsplit("/", 1)[-1].lower()
    ext = leaf.rsplit(".", 1)[-1]
    if ext in FONT:
        return "fonts"
    if ext in LABELS or re.search(
        r"(^|/)(i18n|translations|locales?|l10n)/|/strings\.xml$", path, re.I
    ):
        return "localization"
    if (
        ext in ART
        or leaf == "contents.json"
        or ext == "json"
        and re.search(r"animat|lottie|assets/", path, re.I)
    ):
        return "assets"
    if ext not in CODE:
        return None
    if re.search(r"(^|/)(tests?|specs?)/|[._](test|spec)\.|tests?\.", path, re.I):
        return "tests"
    if ext in ("css", "scss"):
        return "styles"
    if re.search(
        r"router|routing|navigation|coordinator|appdelegate|manifest|routes?\.|^(main|index|app)\.",
        leaf,
    ):
        return "entry"
    if re.search(r"typography|theme|colors?|tokens?|styles?", leaf):
        return "styles"
    return "implementation"


def scan(checkout, terms, inspect=(), limit=10, revision="HEAD", root="."):
    if revision != "HEAD" and not re.fullmatch("[0-9a-fA-F]{7,64}", revision):
        raise ValueError("Use HEAD or a commit hash")
    sha = git(checkout, "rev-parse", "--verify", revision + "^{commit}").strip()
    paths = [
        p for p in git(checkout, "ls-tree", "-rz", "--name-only", sha).split("\0") if p
    ]
    base = PurePosixPath(root)
    if base.is_absolute() or ".." in base.parts:
        raise ValueError("Use a project directory relative to the checkout")
    if base.parts:
        paths = [p for p in paths if p.startswith(str(base) + "/")]
        if not paths:
            raise ValueError("No committed files in the requested project directory")
    queries = {normalize(t) for t in terms} - {""}
    if not queries:
        raise ValueError("Supply one or more screen or action terms")
    inspected = []
    links = set()
    resolved = set()
    for path in dict.fromkeys(inspect):
        if path not in paths or category(path) in ("assets", "fonts", None):
            raise ValueError(f"Select a committed UI source path: {path}")
        oid = git(checkout, "rev-parse", sha + ":" + path).strip()
        if int(git(checkout, "cat-file", "-s", oid)) > 2000000:
            raise ValueError("Inspect a smaller source file")
        lines = git(checkout, "cat-file", "blob", oid).splitlines()
        hits = []
        for i, line in enumerate(lines, 1):
            if any(term in normalize(line) for term in queries) and len(hits) < limit:
                hits.append({"line": i, "text": line.strip()[:240]})
            if len(links) < 250:
                for value in re.findall(r"""["']([\w./@-]{3,110})["']""", line):
                    token = normalize(PurePosixPath(value).stem)
                    if value.startswith("/"):
                        resolved.add(
                            posixpath.normpath(
                                posixpath.join(str(base), value.lstrip("/"))
                            )
                        )
                    else:
                        resolved.add(
                            posixpath.normpath(
                                posixpath.join(posixpath.dirname(path), value)
                            )
                        )
                    if len(token) >= 3:
                        links.add(token)
        inspected.append(dict(path=path, blob=oid, hits=hits))
    groups = {}
    scoped = []
    for path in paths:
        if (
            EXCLUDED.search(str(PurePosixPath(path).relative_to(base)))
            and path not in inspect
        ):
            continue
        scoped.append(path)
        key = category(path)
        if not key:
            continue
        file = PurePosixPath(path)
        name = normalize(file.stem)
        full = normalize(path)
        aliases = {name, normalize(re.sub(r"@\d+x$", "", file.stem))}
        if file.parent.suffix in (".imageset", ".colorset", ".symbolset"):
            aliases.add(normalize(file.parent.stem))
        refs = aliases & links
        hits = [q for q in sorted(queries) if q in full]
        if (
            path not in resolved
            and not hits
            and not refs
            and key in ("implementation", "assets", "tests")
        ):
            continue
        score = (
            100 * (path in resolved)
            + 10 * len(refs)
            + sum(6 if q in aliases else 4 if q in name else 1 for q in hits)
        )
        groups.setdefault(key, []).append(
            (-score, path.count("/"), path, hits, sorted(refs))
        )
    candidates = {
        k: [
            dict(path=p, terms=h, source_literals=r, linked_path=p in resolved)
            for _, _, p, h, r in sorted(rows)[:limit]
        ]
        for k, rows in sorted(groups.items())
    }
    return dict(
        revision=sha, targets=probe(scoped), inspected=inspected, candidates=candidates
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("terms", nargs="+")
    parser.add_argument(
        "--root", default=".", help="App subdirectory in a multi-project checkout"
    )
    parser.add_argument("--inspect", action="append", default=[])
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument(
        "--limit", type=int, choices=range(1, 51), default=10, metavar="1..50"
    )
    args = parser.parse_args()
    try:
        print(json.dumps(scan(**vars(args)), ensure_ascii=False, indent=2))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Discovery failed: {error}")
