"""Compile the toolchain's SwiftSyntax reader, then transform only parsed Swift nodes."""

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).with_name("swift")


def run(command, folder, env, data="", timeout=180):
    p = subprocess.run(
        command,
        cwd=folder,
        env=env,
        input=data,
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout,
    )
    if p.returncode:
        raise ValueError(
            p.stderr[:3200] or f"Swift source reader exited {p.returncode}"
        )
    return p.stdout


def reader_source():
    return (
        (ROOT / "Inputs.swift").read_text() + "\n" + (ROOT / "Source.swift").read_text()
    )


def build(swift, folder, env):
    from swift_build import cache_root, signature

    info = json.loads(run([swift, "-print-target-info"], folder, env))
    host = Path(info["paths"]["runtimeResourcePath"]) / "host"
    if not (host / "SwiftParser.swiftmodule").exists():
        raise ValueError(
            "The Swift toolchain needs SwiftParser and SwiftSyntax in its host directory"
        )
    compiler = [swift, "--driver-mode=swiftc", "-j", "1"]
    gcc = Path.home() / ".local/opt/showtime-swift/gcc/usr"
    if gcc.is_dir():
        compiler.extend(["-Xclang-linker", "--gcc-toolchain=" + str(gcc)])
    binary = folder / "swift-source-reader"
    source = reader_source()
    root = cache_root()
    if root:
        key = signature("swift-reader-v1", compiler, info, source)
        base = root / "syntax" / key
        if (base / binary.name).is_file():
            return base / binary.name
    path = folder / "reader.swift"
    path.write_text(source)
    run(
        [
            *compiler,
            "-I",
            str(host),
            "-L",
            str(host),
            "-Xlinker",
            "-rpath",
            "-Xlinker",
            str(host),
            "-lSwiftSyntax",
            "-lSwiftParser",
            str(path.resolve()),
            "-o",
            str(binary),
        ],
        folder,
        env,
    )
    if root:
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=base, delete=False) as out:
            out.write(binary.read_bytes())
        os.chmod(out.name, 0o700)
        os.replace(out.name, base / binary.name)
    return binary


def inspect(binary, sources, env, index=False):
    data = "".join(json.dumps(body, ensure_ascii=False) + "\n" for body in sources)
    command = [str(binary)]
    if index:
        command.append("--index")
    lines = run(command, binary.parent, env, data).splitlines()
    if len(lines) != len(sources):
        raise ValueError("Incomplete SwiftSyntax results")
    return [json.loads(s) for s in lines]


def rewrite(source, changes):
    # SwiftSyntax offsets count UTF-8 bytes. Never slice Unicode text by these offsets.
    result = bytearray()
    position = 0
    data = source.encode()
    for change in sorted(changes, key=lambda c: c["start"]):
        start, end = change["start"], change["end"]
        if not position <= start <= end <= len(data):
            raise ValueError("Conflicting SwiftSyntax replacements")
        result.extend(data[position:start])
        result.extend(change["text"].encode())
        position = end
    result.extend(data[position:])
    return result.decode()


def prepare(swift, folder, env, inputs, host):
    binary = build(swift, folder, env)
    pending = [
        (module, i, s) for module, files in inputs.items() for i, s in enumerate(files)
    ]
    pending.append(("", 0, host))
    report = []
    updated = {module: list(files) for module, files in inputs.items()}
    for start in range(0, len(pending), 48):
        batch = pending[start : start + 48]
        info = inspect(binary, [s for _, _, s in batch], env)
        for index, (module, i, source) in enumerate(batch):
            record = info[index]
            changes = record["changes"]
            after = rewrite(source, changes)
            if changes or record["issues"]:
                report.append(
                    {
                        "module": module or "Host",
                        "index": i,
                        "input": hashlib.sha256(source.encode()).hexdigest(),
                        "output": hashlib.sha256(after.encode()).hexdigest(),
                        "changes": changes,
                        "issues": record["issues"],
                    }
                )
            if module:
                updated[module][i] = after
            else:
                host = after
    return updated, host, report
