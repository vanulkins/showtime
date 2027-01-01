import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import swift_cpu
import swift_plan
import swift_mount
import swift_sources
from repo_ui import Checkout


class PlannerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.origin = "https://example.org/mobile.git"
        self.git("init", "-q")
        self.git("remote", "add", "origin", self.origin)

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), *args], text=True
        ).strip()

    def put(self, path, data):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(data)

    def repo(self):
        self.git("add", ".")
        self.git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=t@example.org",
            "commit",
            "-qm",
            "test",
        )
        return Checkout(self.root, self.origin, self.git("rev-parse", "HEAD"))

    def test_build_membership(self):
        self.put(
            "Widgets/BUILD.bazel",
            """files = ["**/*.swift"]
swift_library(name="Components", srcs=glob(files,exclude=["Skip.swift"]), deps=["//Base",":local"])
swift_library(name="local",srcs=["Skip.swift"])
""",
        )
        self.put("Widgets/Panel.swift", "import Base")
        self.put("Widgets/Skip.swift", "")
        self.put("Widgets/More/Accessory.swift", "")
        self.put("Widgets/Nested/BUILD", "filegroup(name='Other')")
        self.put("Widgets/Nested/NotInParent.swift", "")
        self.put("Base/BUILD", 'swift_library(name="Base",srcs=["Test.swift"])')
        self.put("Base/Test.swift", "")
        repo = self.repo()
        self.put("Widgets/BUILD.bazel", "raise RuntimeError('uncommitted')")
        spec = swift_plan.plan(repo, ["Widgets/Panel.swift"], inspect="none")
        self.assertEqual(list(spec["libraries"]), ["Base", "local", "Components"])
        self.assertEqual(
            spec["libraries"]["Components"],
            ["Widgets/More/Accessory.swift", "Widgets/Panel.swift"],
        )
        self.assertFalse(spec["resolution"]["unresolved"])

    def test_no_manifest_execution(self):
        self.put(
            "BUILD",
            """open("outside","w").write("bad")
swift_library(name="Panel",srcs=glob(["*.swift"]),deps=run_manifest())
""",
        )
        self.put("Root.swift", "")
        spec = swift_plan.plan(self.repo(), ["Panel"], inspect="none")
        self.assertFalse((self.root / "outside").exists())
        self.assertIn(
            "Unresolved build expression", spec["resolution"]["unresolved"][0]
        )

    def test_numbered_sources_and_memory_mode(self):
        self.put(
            "BUILD",
            """
N = 2
FILES = ["Generated/Part%d.swift" % i for i in range(N)]
swift_library(name="Cards",srcs=FILES,deps=[":Backend"])
objc_library(name="Backend",srcs=["Adapter.mm"],copts=["-fno-objc-arc"])
""",
        )
        self.put("Generated/Part0.swift", "import Backend")
        self.put("Generated/Part1.swift", "")
        self.put("Adapter.mm", "")
        spec = swift_plan.plan(self.repo(), ["Cards"], inspect="none")
        self.assertEqual(
            spec["libraries"]["Cards"],
            ["Generated/Part0.swift", "Generated/Part1.swift"],
        )
        self.assertFalse(spec["objectiveC"]["Backend"]["arc"])
        self.assertEqual(spec["resolution"]["unresolved"], [])

    def test_package(self):
        self.put(
            "Package.swift",
            """import PackageDescription
let package=Package(name:"App",
    products:[.library(name:"App",targets:["Shell"])],
    targets:[
        .target(name:"Styles"),
        .target(name:"Shell",dependencies:[.target(name:"Styles")],path:"UI",exclude:["Examples"]),
        .testTarget(name:"Tests",dependencies:["Shell"])
    ])
""",
        )
        self.put("Sources/Styles/V.swift", "")
        self.put("UI/Main.swift", "")
        self.put("UI/Examples/Skip.swift", "")
        spec = swift_plan.plan(self.repo(), ["Shell"], inspect="none")
        self.assertEqual(
            spec["libraries"],
            {"Styles": ["Sources/Styles/V.swift"], "Shell": ["UI/Main.swift"]},
        )
        self.assertFalse(spec["resolution"]["unresolved"])

    def test_xcode(self):
        self.put(
            "A.xcodeproj/project.pbxproj",
            """// !$*UTF8*$!
{ rootObject=P; objects={
  P = {mainGroup=G; targets=(T,);};
  G = { isa=PBXGroup; children=(V,Auto,); sourceTree="<group>"; };
  V = { isa=PBXFileReference; path="Layout.swift"; sourceTree="<group>"; };
  Auto = {isa=PBXFileSystemSynchronizedRootGroup; path="More"; exceptions=(E,); sourceTree="<group>";};
  E = {target=T; membershipExceptions=("Ignore.swift",);};
  Settings = { buildConfigurations=(Release,); };
  Release = { name=Release; buildSettings={ PRODUCT_NAME="$(TARGET_NAME)"; }; };
  T = { isa=PBXNativeTarget; name="SharedUI"; productName="Old Title"; buildConfigurationList=Settings; buildPhases=(S,Script,); fileSystemSynchronizedGroups=(Auto,); };
  S = { isa=PBXSourcesBuildPhase; files=(F /* Layout.swift */,); };
  F = { isa=PBXBuildFile; fileRef=V; };
  Script = { isa=PBXShellScriptBuildPhase; shellScript="exit 9"; };
};}""",
        )
        self.put("Layout.swift", "")
        self.put("More/Text.swift", "")
        self.put("More/Ignore.swift", "")
        spec = swift_plan.plan(self.repo(), ["Layout.swift"], inspect="none")
        self.assertEqual(
            spec["libraries"], {"SharedUI": ["Layout.swift", "More/Text.swift"]}
        )

    def add_asset(self):
        root = "Assets.xcassets/Badges/"
        self.put(
            root + "Contents.json",
            json.dumps({"properties": {"provides-namespace": True}}),
        )
        images = []
        for scale, color, mode in (
            (2, "red", "light"),
            (3, "green", "light"),
            (2, "blue", "dark"),
        ):
            filename = f"{mode}{scale}.png"
            image = {
                "idiom": "universal",
                "filename": filename,
                "scale": str(scale) + "x",
            }
            if mode == "dark":
                image["appearances"] = [{"appearance": "luminosity", "value": "dark"}]
            images.append(image)
            dest = self.root / root / "Mark.imageset" / filename
            dest.parent.mkdir(exist_ok=True, parents=True)
            Image.new("RGBA", (scale * 4, scale * 4), color).save(dest)
        self.put(root + "Mark.imageset/Contents.json", json.dumps({"images": images}))

    def test_asset_variants(self):
        self.add_asset()
        catalog = swift_plan.Catalog(swift_plan.Tree(self.repo()))
        self.assertTrue(
            catalog.resolve("Badges/Mark", 3, "light")[0].endswith("light3.png")
        )
        self.assertTrue(
            catalog.resolve("Badges/Mark", 3, "dark")[0].endswith("dark2.png")
        )
        self.assertIsNone(catalog.resolve("Mark", 2, "light"))

    def test_source_offsets(self):
        text = "Привет @objc foo"
        pos = len("Привет ".encode())
        self.assertEqual(
            swift_sources.rewrite(text, [{"start": pos, "end": pos + 6, "text": ""}]),
            "Привет foo",
        )

    @unittest.skipUnless(
        sys.platform == "linux"
        and any(
            (p / "include/pango-1.0/pango/pangocairo.h").is_file()
            for p in (
                Path(
                    os.environ.get(
                        "SHOWTIME_GRAPHICS_ROOT",
                        Path.home() / ".local/opt/showtime-graphics-v1/usr",
                    )
                ),
                Path("/usr"),
            )
        ),
        "requires Linux CPU modules",
    )
    def test_pinned_project_to_pixels(self):
        self.add_asset()
        self.put(
            "Package.swift",
            """let package=Package(name:"Base",targets:[.target(name:"Palette"),.target(name:"Screen",dependencies:["Palette"])])""",
        )
        self.put(
            "Sources/Palette/Size.swift",
            "import Foundation\npublic let extent:CGFloat = 40",
        )
        self.put(
            "Sources/Screen/Screen.swift",
            """
import UIKit
import Palette
public final class Tile: UIView {
    public override init(frame: CGRect) {
        super.init(frame: frame)
        backgroundColor = .white
        let image = UIImage(named: "Badges/Mark")!
        let view=UIImageView(image:image)
        view.frame=CGRect(x:0,y:0,width:extent,height:extent)
        addSubview(view)
        let field = UITextField(frame: CGRect(x: 0, y: 0, width: 40, height: 40))
        field.textColor = .black
        addSubview(field)
    }
    public required init?(coder:NSCoder){return nil}
}
""",
        )
        repo = self.repo()
        self.put("Sources/Palette/Size.swift", "not valid Swift")
        spec = swift_plan.plan(
            repo,
            ["Sources/Screen/Screen.swift"],
            viewport=(44, 48),
            scale=2,
            style="dark",
            inspect="all",
        )
        self.assertEqual(spec["resolution"]["unresolved"], [])
        self.assertEqual(spec["assetScales"], {"Badges/Mark": 2})
        host = self.root / "host.swift"
        host.write_text(
            swift_mount.host(
                spec,
                "view:Tile",
                [
                    ["sample", "tile"],
                    ["down", 10, 10],
                    ["wait", 1],
                    ["move", 12, 11],
                    ["up"],
                    ["type", "A"],
                    ["type", "5"],
                    ["sample", "after"],
                ],
            )
        )
        swift_cpu.render(repo, spec, self.root / "out", host, True)
        with Image.open(self.root / "out/ui-sources/tile.png") as im:
            self.assertEqual(im.getpixel((20, 20)), (0, 0, 255))
            self.assertEqual(im.getpixel((86, 90)), (255, 255, 255))

        with Image.open(self.root / "out/ui-sources/after.png") as im:
            self.assertIn((0, 0, 0), set(im.convert("RGB").getdata()))
        layout = json.loads((self.root / "out/ui-sources/layout.json").read_text())
        field = layout["frames"]["after"]["children"][0]["children"][-1]
        self.assertEqual(field["text"], "A5")
        self.assertEqual(field["selection"], [2, 0])

    @unittest.skipUnless(
        shutil.which("swift")
        or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists(),
        "optional Swift toolchain",
    )
    def test_focus_retains_external_conformance_extension(self):
        self.put(
            "Package.swift",
            """import PackageDescription
let package=Package(name:"App",
    products:[.library(name:"App",targets:["Shell"])],
    targets:[
        .target(name:"Core"),
        .target(name:"Shell",dependencies:[.target(name:"Core")],path:"UI")
    ])
""",
        )
        self.put(
            "Sources/Core/Tile.swift",
            """public final class Tile {
    public init() {}
}
""",
        )
        self.put(
            "UI/Screen.swift",
            """import Core
public protocol Renderable {}
extension Tile: Renderable {}
public func makeTile() -> Renderable {
    return Tile()
}
""",
        )
        repo = self.repo()
        spec = swift_plan.plan(repo, ["Shell"], inspect="none", focus=["Shell.makeTile"])
        self.assertEqual(spec["resolution"]["unresolved"], [])
        self.assertIn("UI/Screen.swift", spec["slices"])
        source = (self.root / "UI/Screen.swift").read_text()
        start = source.index("extension Tile: Renderable")
        end = start + len("extension Tile: Renderable {}")
        kept = spec["slices"]["UI/Screen.swift"]["keep"]
        self.assertTrue(any(a <= start and end <= b for a, b in kept), kept)

    def test_mount_is_gesture_only(self):
        spec = {"app": "Kit", "libraries": {"Kit": ["Screen.swift"]}, "graphics": True}
        for step in (
            ["draw", "rect"],
            ["up"],
            ["wait", True],
            ["down", 1, 1],
            ["move", 0, 1],
        ):
            with self.assertRaises(ValueError):
                swift_mount.host(spec, "controller:Screen", [step, ["sample", "end"]])
        with self.assertRaises(ValueError):
            swift_mount.host(spec, "view:Foo();run()")
        program = swift_mount.host(
            spec, "node:Root", [["type", "injected()"], ["sample", "end"]]
        )
        self.assertNotIn("injected()", program)
