import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import objc_cpu


class Project:
    files = {
        "Size.hpp": "int sizeFor(int);",
        "Size.cpp": """
#include "Size.hpp"
#include <vector>
int sizeFor(int n) { std::vector<int> sizes{n, n*2}; return sizes.at(1); }
""",
        "Measure.mm": """
#import <Foundation/Foundation.h>
#include "Size.hpp"
#if __has_feature(objc_arc)
#error Expected manual memory management
#endif
extern "C" int measure(void) {
    @autoreleasepool { return sizeFor((int)[@"test" length]); }
}
""",
    }
    blobs = {name: ("test",) for name in files}

    def read(self, path):
        return self.files[path]


class MixedBuild(unittest.TestCase):
    @unittest.skipUnless(
        (
            Path(
                os.environ.get(
                    "SHOWTIME_OBJC_PREFIX", Path.home() / ".local/opt/showtime-objc-v1"
                )
            )
            / "include/Foundation/Foundation.h"
        ).exists(),
        "requires Linux Objective-C runtime and C++ headers",
    )
    def test_native_mixed(self):
        env = os.environ.copy()
        hashes = {}
        with tempfile.TemporaryDirectory() as tmp:
            objc_cpu.build(
                Project(),
                {"Sizing": {"files": list(Project.files), "arc": False}},
                Path(tmp),
                hashes,
                env,
            )
            self.assertEqual(set(hashes), set(Project.files))
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    'import ctypes; assert ctypes.CDLL("./libSTNative.so").measure() == 8',
                ],
                env=env,
                cwd=tmp,
                check=True,
            )
