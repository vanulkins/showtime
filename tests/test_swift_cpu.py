import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import swift_cpu


def c_compiler():
    for candidate in (shutil.which("cc"), shutil.which("clang")):
        if candidate:
            return candidate
    local = (
        Path(
            os.environ.get(
                "SHOWTIME_SWIFT_ROOT",
                Path.home() / ".local/opt/showtime-swift/tool/usr",
            )
        )
        / "bin/clang"
    )
    return str(local) if local.is_file() else None
from layers import Scene
from ui_fidelity import check_ui

SOURCE = """
import UIKit

final class Tile: UIView {
    let avatar = UIImageView()
    let name = UILabel()
    override init(frame: CGRect) {
        super.init(frame: frame)
        backgroundColor = .white
        avatar.image = UIImage(named: "badge")
        avatar.clipsToBounds = true
        name.text = "Swift"
        name.textAlignment = .center
        name.font = .systemFont(ofSize: 15, weight: .semibold)
        addSubview(avatar)
        addSubview(name)
    }
    required init?(coder: NSCoder) { fatalError() }
    override func layoutSubviews() {
        let edge = bounds.width / 2
        avatar.frame = CGRect(x: edge/2, y: 8, width: edge, height: edge)
        avatar.layer.cornerRadius = edge/2
        name.frame = CGRect(x: 0, y: avatar.frame.maxY, width: bounds.width, height: 24)
    }
}
final class Other: UIViewController {
    override func viewDidLoad() {
        view.backgroundColor = .black
        let box = UIView(frame: CGRect(x: 8, y: 8, width: 40, height: 40))
        box.backgroundColor = .green
        view.addSubview(box)
    }
}
"""


class SwiftCPU(unittest.TestCase):
    def test_paint(self):
        tree = dict(
            frame=[0, 0, 50, 50],
            alpha=1,
            hidden=False,
            clip=False,
            radius=0,
            border=0,
            children=[],
            fill=[1, 1, 1, 1],
        )
        tree["children"].append(
            dict(
                tree, children=[], frame=[10, 10, 20, 20], fill=[1, 0, 0, 1], alpha=0.5
            )
        )
        image = swift_cpu.draw(tree, 1, None, {}, {}, {})
        self.assertEqual(image.getpixel((14, 14)), (255, 127, 127, 255))

    @unittest.skipUnless(
        (
            shutil.which("swift")
            or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists()
        )
        and shutil.which("git"),
        "optional Swift toolchain",
    )
    def test_swift_source_to_scene(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(path), *args], text=True
                ).strip()

            git("init", "-q")
            url = "https://example.org/ui"
            git("remote", "add", "origin", url)
            (path / "Views.swift").write_text(SOURCE)
            Image.new("RGB", (100, 100), "red").save(path / "badge.png")
            git("add", "Views.swift", "badge.png")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=t@example.org",
                "commit",
                "-qm",
                "init",
            )
            rev = git("rev-parse", "HEAD")
            (path / "Views.swift").write_text("fatalError()")
            repo = swift_cpu.Checkout(path, url, rev)
            spec = dict(
                app="Demo",
                repository=url,
                viewport=[100, 218],
                scale=2,
                sources=["Views.swift"],
                assets={"badge": "badge.png"},
            )
            out = path / "run"
            swift_cpu.render(repo, spec, out)
            with Image.open(out / "ui-sources/Tile.png") as im:
                self.assertEqual(im.getpixel((100, 66)), (255, 0, 0))
                self.assertEqual(im.getpixel((51, 17)), (255, 255, 255))
            with Image.open(out / "ui-sources/Other.png") as im:
                self.assertEqual(im.getpixel((25, 25)), (0, 255, 0))
            report = json.loads((out / "capture-check.json").read_text())
            self.assertEqual(report["runtime"]["frames_checked"], 120)
            plan = json.loads((out / "scene.json").read_text())
            plan["ui"]["require_app_frames"] = True
            with self.assertRaisesRegex(ValueError, "independent"):
                check_ui(plan, out, Scene(plan, out))

    @unittest.skipUnless(
        shutil.which("swift")
        or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists(),
        "optional Swift toolchain",
    )
    def test_existing_controls_in_scrolled_nodes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/ui"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            git("remote", "add", "origin", url)
            (root / "Library.swift").write_text("""
import UIKit
import AsyncDisplayKit
public final class Container: ASDisplayNode {
    public override func layout() { self.clipsToBounds = true }
}
""")
            (root / "Screen.swift").write_text("""
import UIKit
final class Control: UIButton {
    func setup() {
        self.addTarget(self, action: #selector(self.change), for: .touchUpInside)
    }
    @objc private func change() { backgroundColor = .green }
}
""")
            git("add", ".")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Source",
            )
            host = root / "Host.swift"
            host.write_text("""
#if os(Linux)
import Widgets
#endif
// @source Screen.swift:Control
final class Gate: UITextFieldDelegate {
    func textField(_ field:UITextField,shouldChangeCharactersIn range:NSRange,replacementString s:String)->Bool { s != "x" }
}
let field = UITextField()
let gate = Gate()
field.delegate = gate
field.insertText("x")
field.insertText("A")
precondition(field.text=="A")
field.insertText("👩🏽‍💻")
field.deleteBackward()
precondition(field.text=="A")
field.selectAll(nil)
field.insertText("x")
precondition(field.text=="A")
field.insertText("150")
precondition(field.text=="150")
field.selectAll(nil)
field.deleteBackward()
field.deleteBackward()
precondition(field.text=="")
field.autocorrectionType = .no
field.autocapitalizationType = .none
let root = Container()
root.frame = CGRect(x:0,y:0,width:100,height:218)
root.backgroundColor = .white
let scroll = ASScrollNode()
scroll.frame = CGRect(x:10,y:15,width:70,height:60)
root.addSubnode(scroll)
scroll.scrollView.contentOffset=CGPoint(x:0,y:40)
let button=Control(frame:CGRect(x:0,y:40,width:60,height:50))
button.setup()
button.backgroundColor = .red
scroll.view.addSubview(button)
let label=UILabel()
label.text="Label"
label.sizeToFit()
precondition(label.bounds.width>10)
stSample("start",root)
precondition(!root.view.stTap(CGPoint(x:20,y:90)))
precondition(root.view.stTap(CGPoint(x:20,y:25)))
stSample("finish",root)
""")
            modules = sys.platform == "linux"
            spec = dict(
                app="UI",
                repository=url,
                viewport=[100, 218],
                scale=1,
                sources=[] if modules else ["Library.swift"],
                lowerControls=True,
            )
            if modules:
                spec["libraries"] = {"Widgets": ["Library.swift"]}
            repo = swift_cpu.Checkout(root, url, git("rev-parse", "HEAD"))
            swift_cpu.render(repo, spec, root / "run", host, modules)
            for name, color in [("start", (255, 0, 0)), ("finish", (0, 255, 0))]:
                with Image.open(root / "run/ui-sources" / (name + ".png")) as img:
                    self.assertEqual(img.getpixel((20, 25))[:3], color)
                    self.assertEqual(img.getpixel((20, 90))[:3], (255, 255, 255))

    @unittest.skipUnless(
        shutil.which("swift")
        or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists(),
        "optional Swift toolchain",
    )
    def test_pasteboard_and_vector(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/ui"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            git("remote", "add", "origin", url)
            (root / "Marker.swift").write_text("import UIKit\n")
            git("add", "Marker.swift")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Marker",
            )
            host = root / "Host.swift"
            host.write_text("""
let pasteboard = UIPasteboard.general
precondition(pasteboard.string == nil && !pasteboard.hasStrings && pasteboard.changeCount == 0)
pasteboard.string = "address"
precondition(pasteboard.string == "address" && pasteboard.hasStrings)
precondition(pasteboard.changeCount == 1)
pasteboard.string = "address"
precondition(pasteboard.changeCount == 1)
pasteboard.setString("link")
precondition(pasteboard.string == "link" && pasteboard.strings == ["link"] && pasteboard.changeCount == 2)
pasteboard.string = nil
precondition(!pasteboard.hasStrings && pasteboard.changeCount == 3)
let vector = CGVector(dx: 3, dy: -4)
precondition(vector == CGVector(dx: 3, dy: -4) && vector != CGVector.zero)
precondition(CGVector.zero.dx == 0 && CGVector.zero.dy == 0)
let root = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
root.backgroundColor = .white
let box = UIView(frame: CGRect(x: 1, y: 1, width: 8, height: 8))
box.backgroundColor = .red
root.addSubview(box)
stSample("start", root)
""")
            modules = sys.platform == "linux"
            spec = dict(
                app="UI",
                repository=url,
                viewport=[10, 10],
                scale=1,
                sources=["Marker.swift"],
                lowerControls=True,
            )
            repo = swift_cpu.Checkout(root, url, git("rev-parse", "HEAD"))
            swift_cpu.render(repo, spec, root / "run", host, modules)
            output = json.loads((root / "run/ui-sources/layout.json").read_text())
            self.assertIn("start", output["frames"])

    @unittest.skipUnless(
        sys.platform == "linux" and c_compiler() and shutil.which("ar"),
        "requires Linux Swift and a C archiver",
    )
    def test_static_library_host_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/ui"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            git("remote", "add", "origin", url)
            (root / "Marker.swift").write_text("import UIKit\n")
            git("add", "Marker.swift")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Marker",
            )
            (root / "fixture.c").write_text(
                "int st_static_fixture_value(void) { return 42; }\n"
            )
            obj = root / "fixture.o"
            archive = root / "libfixture.a"
            subprocess.check_call(
                [c_compiler(), "-c", str(root / "fixture.c"), "-o", str(obj)]
            )
            subprocess.check_call(["ar", "rcs", str(archive), str(obj)])
            host = root / "Host.swift"
            host.write_text("""
@_silgen_name("st_static_fixture_value")
func st_static_fixture_value() -> Int32
let root = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
root.backgroundColor = .white
let box = UIView(frame: CGRect(x: 1, y: 1, width: 8, height: 8))
box.backgroundColor = st_static_fixture_value() == 42 ? .red : .blue
root.addSubview(box)
stSample("linked", root)
""")
            spec = dict(
                app="Static",
                repository=url,
                viewport=[10, 10],
                scale=1,
                sources=[],
                lowerControls=True,
                staticLibraries=[
                    {"name": "fixture", "archive": str(archive), "includes": []}
                ],
            )
            repo = swift_cpu.Checkout(root, url, git("rev-parse", "HEAD"))
            swift_cpu.render(repo, spec, root / "run", host, True)
            output = json.loads((root / "run/ui-sources/layout.json").read_text())
            self.assertIn("linked", output["frames"])
            with Image.open(root / "run/ui-sources/linked.png") as im:
                self.assertEqual(im.getpixel((5, 5))[:3], (255, 0, 0))

    @unittest.skipUnless(
        sys.platform == "linux"
        and (
            shutil.which("swift")
            or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists()
        ),
        "requires Linux Swift toolchain",
    )
    def test_empty_image_and_run_delegate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/ui"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            git("remote", "add", "origin", url)
            (root / "Marker.swift").write_text("import UIKit\n")
            git("add", "Marker.swift")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Marker",
            )
            host = root / "Host.swift"
            host.write_text("""
import CoreText
let empty = UIImage()
precondition(empty.cgImage == nil && empty.size == .zero && empty.scale == 1)
precondition(empty.name == "" && empty.pngData() == nil)
precondition(empty.withRenderingMode(.alwaysTemplate) === empty)
let root = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
root.backgroundColor = .white
let box = UIView(frame: CGRect(x: 1, y: 1, width: 8, height: 8))
box.backgroundColor = .red
root.addSubview(box)
stSample("start", root)

precondition(kCTRunDelegateVersion1 == kCTRunDelegateCurrentVersion)
precondition(kCTRunDelegateAttributeName == "CTRunDelegate")
func probeDelegateDealloc() -> Bool {
    var count = 0
    var pointer: UnsafeMutableRawPointer?
    let marker = UnsafeMutableRawPointer.allocate(byteCount: 1, alignment: 1)
    var callbacks = CTRunDelegateCallbacks(
        version: kCTRunDelegateCurrentVersion,
        dealloc: { refCon in
            count += 1
            pointer = refCon
        },
        getAscent: { _ in 11.0 },
        getDescent: { _ in -3.0 },
        getWidth: { _ in 24.0 }
    )
    var delegate: CTRunDelegate? = CTRunDelegateCreate(&callbacks, marker)
    precondition(delegate != nil)
    precondition(CTRunDelegateGetRefCon(delegate!) == marker)
    delegate = nil
    return count == 1 && pointer == marker
}
precondition(probeDelegateDealloc())
func probeDelegateAttribute() -> Bool {
    var callbacks = CTRunDelegateCallbacks(
        version: kCTRunDelegateCurrentVersion,
        dealloc: { _ in },
        getAscent: { _ in 11.0 },
        getDescent: { _ in -3.0 },
        getWidth: { _ in 24.0 }
    )
    let marker = UnsafeMutableRawPointer.allocate(byteCount: 1, alignment: 1)
    let delegate = CTRunDelegateCreate(&callbacks, marker)!
    let key = NSAttributedString.Key(kCTRunDelegateAttributeName)
    let text = NSAttributedString(string: "&", attributes: [key: delegate])
    let stored = text.attribute(key, at: 0, effectiveRange: nil) as? CTRunDelegate
    return stored === delegate && CTRunDelegateGetRefCon(stored!) == marker
}
precondition(probeDelegateAttribute())
func probeDelegateRuns() -> Bool {
    var callbacks = CTRunDelegateCallbacks(
        version: kCTRunDelegateCurrentVersion,
        dealloc: { _ in },
        getAscent: { _ in 11.0 },
        getDescent: { _ in -3.0 },
        getWidth: { _ in 24.0 }
    )
    let marker1 = UnsafeMutableRawPointer.allocate(byteCount: 1, alignment: 1)
    let marker2 = UnsafeMutableRawPointer.allocate(byteCount: 1, alignment: 1)
    let first = CTRunDelegateCreate(&callbacks, marker1)!
    let second = CTRunDelegateCreate(&callbacks, marker2)!
    let key = NSAttributedString.Key(kCTRunDelegateAttributeName)
    let result = NSMutableAttributedString()
    result.append(NSAttributedString(string: "a", attributes: [key: first]))
    result.append(NSAttributedString(string: "b", attributes: [key: second]))
    return result.string == "ab"
}
precondition(probeDelegateRuns())
""")
            spec = dict(
                app="UI",
                repository=url,
                viewport=[10, 10],
                scale=1,
                sources=["Marker.swift"],
                lowerControls=True,
            )
            repo = swift_cpu.Checkout(root, url, git("rev-parse", "HEAD"))
            swift_cpu.render(repo, spec, root / "run", host, True)
            output = json.loads((root / "run/ui-sources/layout.json").read_text())
            self.assertIn("start", output["frames"])

    @unittest.skipUnless(
        sys.platform == "linux"
        and (
            shutil.which("swift")
            or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists()
        ),
        "requires Linux Swift toolchain",
    )
    def test_attributed_string_paragraph_styles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/ui"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            git("remote", "add", "origin", url)
            (root / "Marker.swift").write_text("import UIKit\n")
            git("add", "Marker.swift")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Marker",
            )
            host = root / "Host.swift"
            host.write_text("""
import UIKit
func style() -> NSMutableParagraphStyle {
    let value = NSMutableParagraphStyle()
    value.alignment = .center
    return value
}
let font = UIFont.systemFont(ofSize: 13)
let color = UIColor(rgb: 0xffffff)
let first = NSAttributedString(
    string: "first ",
    attributes: [.font: font, .foregroundColor: color, .paragraphStyle: style()]
)
let second = NSAttributedString(
    string: "second",
    attributes: [.font: font, .foregroundColor: color, .paragraphStyle: style()]
)
let result = NSMutableAttributedString()
result.append(first)
result.append(second)
precondition(result.string == "first second" && result.length == 12)
let paragraph = result.attribute(.paragraphStyle, at: 0, effectiveRange: nil) as? NSParagraphStyle
precondition(paragraph?.alignment == .center)
let root = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
root.backgroundColor = .white
let box = UIView(frame: CGRect(x: 1, y: 1, width: 8, height: 8))
box.backgroundColor = result.length == 12 ? .red : .blue
root.addSubview(box)
stSample("paragraph", root)
""")
            spec = dict(
                app="UI",
                repository=url,
                viewport=[10, 10],
                scale=1,
                sources=["Marker.swift"],
                lowerControls=True,
            )
            repo = swift_cpu.Checkout(root, url, git("rev-parse", "HEAD"))
            swift_cpu.render(repo, spec, root / "run", host, True)
            with Image.open(root / "run/ui-sources/paragraph.png") as im:
                self.assertEqual(im.getpixel((5, 5))[:3], (255, 0, 0))

    @unittest.skipUnless(
        sys.platform == "linux"
        and (
            shutil.which("swift")
            or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists()
        ),
        "requires Linux Swift toolchain",
    )
    def test_display_image_node_is_unambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/ui"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            git("remote", "add", "origin", url)
            (root / "Node.swift").write_text("""
import UIKit
import AsyncDisplayKit
open class ASImageNode: ASDisplayNode {
    public var image: UIImage?
    public override init() {
        super.init(viewBlock: { UIImageView() })
    }
}
""")
            git("add", "Node.swift")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Node",
            )
            host = root / "Host.swift"
            host.write_text("""
import Display
let root = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
root.backgroundColor = .white
let node = ASImageNode()
node.frame = CGRect(x: 1, y: 1, width: 8, height: 8)
node.backgroundColor = .red
root.addSubview(node.view)
stSample("display-image-node", root)
""")
            spec = dict(
                app="UI",
                repository=url,
                viewport=[10, 10],
                scale=1,
                graphics=True,
                sources=[],
                libraries={"Display": ["Node.swift"]},
            )
            repo = swift_cpu.Checkout(root, url, git("rev-parse", "HEAD"))
            swift_cpu.render(repo, spec, root / "run", host, True)
            with Image.open(root / "run/ui-sources/display-image-node.png") as im:
                self.assertEqual(im.getpixel((5, 5))[:3], (255, 0, 0))

    @unittest.skipUnless(
        sys.platform == "linux"
        and (
            shutil.which("swift")
            or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists()
        ),
        "requires Linux Swift toolchain",
    )
    def test_bezier_path_setter_and_shape_layer_mask(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/ui"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            git("remote", "add", "origin", url)
            (root / "Marker.swift").write_text("import UIKit\n")
            git("add", "Marker.swift")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Marker",
            )
            host = root / "Host.swift"
            host.write_text("""
import UIKit
let root = UIView(frame: CGRect(x: 0, y: 0, width: 20, height: 10))
root.backgroundColor = .blue
let shapePath = CGMutablePath()
shapePath.addRect(CGRect(x: 0, y: 0, width: 10, height: 10))
let bezier = UIBezierPath()
bezier.move(to: CGPoint(x: 15, y: 5))
bezier.addLine(to: CGPoint(x: 19, y: 5))
bezier.cgPath = shapePath
precondition(bezier.cgPath.boundingBox == CGRect(x: 0, y: 0, width: 10, height: 10))
let left = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
left.backgroundColor = .red
let leftMask = CAShapeLayer()
leftMask.path = bezier.cgPath
left.layer.mask = leftMask
root.addSubview(left)
let right = UIView(frame: CGRect(x: 10, y: 0, width: 10, height: 10))
right.backgroundColor = .red
let rightMask = CAShapeLayer()
rightMask.path = UIBezierPath(roundedRect: CGRect(x: 0, y: 0, width: 10, height: 10), cornerRadius: 5).cgPath
right.layer.mask = rightMask
root.addSubview(right)
stSample("masked", root)
""")
            spec = dict(
                app="UI",
                repository=url,
                viewport=[20, 10],
                scale=1,
                graphics=True,
                sources=["Marker.swift"],
                lowerControls=True,
            )
            repo = swift_cpu.Checkout(root, url, git("rev-parse", "HEAD"))
            swift_cpu.render(repo, spec, root / "run", host, True)
            with Image.open(root / "run/ui-sources/masked.png") as im:
                self.assertEqual(im.getpixel((5, 5))[:3], (255, 0, 0))
                self.assertEqual(im.getpixel((15, 5))[:3], (255, 0, 0))
                self.assertEqual(im.getpixel((10, 0))[:3], (0, 0, 255))
                self.assertEqual(im.getpixel((10, 9))[:3], (0, 0, 255))

    @unittest.skipUnless(
        sys.platform == "linux"
        and (
            shutil.which("swift")
            or (Path.home() / ".local/opt/showtime-swift/bin/swift").exists()
        ),
        "requires Linux Swift toolchain",
    )
    def test_display_image_node_content_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.org/ui"

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            git("remote", "add", "origin", url)
            (root / "Node.swift").write_text("""
import UIKit
import AsyncDisplayKit
open class ASImageNode: ASDisplayNode {
    public override init() {
        super.init()
    }
}
""")
            Image.new("RGB", (4, 4), "red").save(root / "dot.png")
            git("add", "Node.swift", "dot.png")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Node",
            )
            host = root / "Host.swift"
            host.write_text("""
import Display
let root = UIView(frame: CGRect(x: 0, y: 0, width: 20, height: 10))
root.backgroundColor = .blue
let node = ASImageNode()
node.contentMode = .center
precondition(node.contentMode == .center)
let image = UIImage(named: "dot")!
node.contents = image.cgImage
node.contentsScale = image.scale
let view = node.view
precondition(view.contentMode == .center)
view.frame = CGRect(x: 0, y: 0, width: 10, height: 10)
root.addSubview(view)
let icon = UIImageView()
icon.frame = CGRect(x: 10, y: 0, width: 10, height: 10)
icon.backgroundColor = .blue
icon.contentMode = .center
icon.image = image
root.addSubview(icon)
stSample("node-content-mode", root)
""")
            spec = dict(
                app="UI",
                repository=url,
                viewport=[20, 10],
                scale=1,
                graphics=True,
                sources=[],
                libraries={"Display": ["Node.swift"]},
                assets={"dot": "dot.png"},
            )
            repo = swift_cpu.Checkout(root, url, git("rev-parse", "HEAD"))
            swift_cpu.render(repo, spec, root / "run", host, True)
            with Image.open(root / "run/ui-sources/node-content-mode.png") as im:
                self.assertEqual(im.getpixel((5, 5))[:3], (255, 0, 0))
                self.assertEqual(im.getpixel((1, 1))[:3], (0, 0, 255))
                self.assertEqual(im.getpixel((15, 5))[:3], (255, 0, 0))
                self.assertEqual(im.getpixel((11, 1))[:3], (0, 0, 255))
