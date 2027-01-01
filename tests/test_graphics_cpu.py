import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graphics_cpu
import swift_cpu
import swift_images

SOURCE = r"""
import UIKit
import CoreText
import AsyncDisplayKit
import ImageIO

final class TypesetNode: ASDisplayNode {
    override class func draw(_ bounds: CGRect, withParameters parameters: Any?,
                             isCancelled: () -> Bool, isRasterizing: Bool) {
        let c = UIGraphicsGetCurrentContext()!
        let f = UIFont.systemFont(ofSize:16)
        let ink = UIColor(red:0,green:0,blue:1,alpha:1)
        let attr = NSMutableAttributedString(string:"abc\nпример 😀 14 אב",attributes:[.font:f,.foregroundColor:ink])
        attr.addAttribute(.font,value:UIFont.boldSystemFont(ofSize:16),range:NSRange(location:0,length:3))
        let ts = CTTypesetterCreateWithAttributedString(attr)
        let n = CTTypesetterSuggestLineBreak(ts,0,500)
        precondition(n==4)
        let line = CTTypesetterCreateLine(ts,CFRange(location:n,length:attr.length-n))
        let runs = CTLineGetGlyphRuns(line) as! [CTRun]
        precondition(runs.contains { CTRunGetStatus($0).contains(.rightToLeft) })
        var indices: [Int] = []
        for run in runs {
            let count = CTRunGetGlyphCount(run)
            var indexes = Array(repeating:0,count:count)
            CTRunGetStringIndices(run,CFRangeMake(0,0),&indexes)
            indices += indexes
        }
        let digits = (attr.string as NSString).range(of:"14").location
        precondition(indices.contains(digits))
        let x = CTLineGetOffsetForStringIndex(line,digits,nil)
        precondition(CTLineGetStringIndexForPosition(line,CGPoint(x:x,y:0)) == digits)
        let marker = NSAttributedString(string:"…",attributes:[.font:f,.init(kCTForegroundColorFromContextAttributeName):true])
        let cut = CTLineCreateTruncatedLine(line,82,.end,CTLineCreateWithAttributedString(marker))!
        precondition(CTLineGetTypographicBounds(cut,nil,nil,nil)<=82)
        c.textMatrix = CGAffineTransform(scaleX:1,y:-1)
        c.textPosition = CGPoint(x:3,y:21)
        c.setFillColor(UIColor.white.cgColor)
        CTLineDraw(cut,c)
    }
}
"""

HOST = """
import ImageIO
import AVFoundation
let parent = UIView(frame:UIScreen.main.bounds)
parent.backgroundColor = .white
let label = TypesetNode()
label.frame = CGRect(x:0,y:0,width:140,height:30)
parent.addSubnode(label)
let img = UIGraphicsImageRenderer(size:CGSize(width:24,height:24)).image { c in
    c.cgContext.setFillColor(UIColor.red.cgColor)
    c.cgContext.fillEllipse(in:CGRect(x:0,y:0,width:24,height:24))
}
let caps = img.resizableImage(withCapInsets:UIEdgeInsets(top:11,left:11,bottom:11,right:11))
let badge = ASDisplayNode()
badge.frame = CGRect(x:10,y:46,width:120,height:24)
ASDisplayNodeSetResizableContents(badge.layer,caps)
parent.addSubnode(badge)
let data = img.pngData()!
let source = CGImageSourceCreateWithData(data,nil)!
let thumb = CGImageSourceCreateThumbnailAtIndex(source,0,[kCGImageSourceThumbnailMaxPixelSize:12])!
precondition(thumb.width==12 && thumb.height==12)
var pixels: CVPixelBuffer?
precondition(CVPixelBufferCreate(nil,1,1,kCVPixelFormatType_32ARGB,nil,&pixels)==0)
let bytes = CVPixelBufferGetBaseAddress(pixels!)!.assumingMemoryBound(to:UInt8.self)
bytes[0]=255; bytes[1]=0; bytes[2]=255; bytes[3]=0
var format: CMVideoFormatDescription?
CMVideoFormatDescriptionCreateForImageBuffer(allocator:nil,imageBuffer:pixels!,formatDescriptionOut:&format)
let tick = CMTimeMake(value:1,timescale:60)
var timing = CMSampleTimingInfo(duration:tick,presentationTimeStamp:tick,decodeTimeStamp:tick)
var sample: CMSampleBuffer?
CMSampleBufferCreateForImageBuffer(allocator:nil,imageBuffer:pixels!,dataReady:true,makeDataReadyCallback:nil,refcon:nil,formatDescription:format!,sampleTiming:&timing,sampleBufferOut:&sample)
let attachments = CMSampleBufferGetSampleAttachmentsArray(sample!,createIfNecessary:true)!
(attachments[0] as! NSMutableDictionary).setValue(true,forKey:kCMSampleAttachmentKey_DisplayImmediately)
let media = AVSampleBufferDisplayLayer()
media.enqueue(sample!)
media.frame = CGRect(x:0,y:76,width:10,height:10)
parent.layer.addSublayer(media)
stSample("start",parent)

let transform=CATransform3DRotate(CATransform3DMakeScale(2,3,1),.pi / 4,0,0,1)
precondition(NSValue(caTransform3D:transform).caTransform3DValue==transform)
let inverted=CATransform3DConcat(transform,CATransform3DInvert(transform))
precondition(abs(inverted.m11-1) < 1e-8 && abs(inverted.m21)<1e-8)
final class Listener:NSObject,CAAnimationDelegate {
    var events=[Bool]()
    func animationDidStop(_ a:CAAnimation,finished:Bool) { events.append(finished) }
}
let listener=Listener()
let shape=CAShapeLayer()
shape.frame=CGRect(x:90,y:71,width:24,height:24)
shape.path=UIBezierPath(ovalIn:shape.bounds).cgPath
shape.fillColor=UIColor.blue.cgColor
parent.layer.addSublayer(shape)
let movement=CABasicAnimation(keyPath:"position")
movement.fromValue=NSValue(cgPoint:CGPoint(x:22,y:83))
movement.toValue=NSValue(cgPoint:shape.position)
movement.timingFunction=CAMediaTimingFunction(name:.linear)
movement.duration=1
movement.delegate=listener
var committed=0
CATransaction.begin()
CATransaction.setCompletionBlock { committed+=1 }
shape.add(movement,forKey:"move")
CATransaction.commit()
movement.toValue=NSValue(cgPoint:CGPoint(x:122,y:83))
for _ in 0..<30 { STClock.advance() }
precondition(shape.presentation()!.position.x==62 && shape.position.x==102)
stSample("mid",parent)
for _ in 0..<30 { STClock.advance() }
precondition(listener.events==[true] && committed==1 && shape.animationKeys()==nil)
shape.add(movement,forKey:"move")
shape.removeAllAnimations()
precondition(listener.events==[true,false])
let gradient=CAGradientLayer()
gradient.frame=CGRect(x:0,y:30,width:140,height:10)
gradient.colors=[UIColor.red.cgColor,UIColor.blue.cgColor]
gradient.startPoint=CGPoint(x:0,y:0.5)
gradient.endPoint=CGPoint(x:1,y:0.5)
let mask=CALayer()
mask.frame=CGRect(x:20,y:0,width:100,height:10)
mask.backgroundColor=UIColor.black.cgColor
gradient.mask=mask
parent.layer.addSublayer(gradient)
stSample("end",parent)
final class ListenerTest:NSObject,UIScrollViewDelegate {
    private(set) var marks=[String]()
    @objc func drag(_ gesture:UIPanGestureRecognizer) {
        if gesture.state == .ended { marks.append("drag") }
    }
    @objc private func after(_ timer:Timer) { marks.append("timer") }
    @objc func down(_ sender:ASControlNode) { marks.append(sender.isHighlighted ? "down" : "not highlighted") }
    @objc func finish(_ sender:ASControlNode) { marks.append(sender.isHighlighted ? "wrong" : "up") }
    func scrollViewWillBeginDragging(_ scrollView:UIScrollView) { marks.append("start") }
    func scrollViewDidEndDecelerating(_ scrollView:UIScrollView) { marks.append("stop") }
    func run() {
        let control=ASControlNode()
        // Литерал и комментарий с #selector(self.finish(_:)) должны остаться неизменными.
        let example="@objc #selector(self.finish(_:))"
        precondition(example.hasPrefix("@objc #selector"))
        control.frame=CGRect(x:0,y:0,width:40,height:30)
        control.addTarget(self,action:#selector(self.down(_:)),forControlEvents:.touchDown)
        control.addTarget(self,
                          action: #selector(self.finish(_:)),
                          forControlEvents:.touchUpInside)
        precondition(control.view.stBeginTouch(CGPoint(x:8,y:4)) && control.isTracking)
        precondition(control.view.stEndTouch() && !control.isTracking)
        let scroll=UIScrollView(frame:UIScreen.main.bounds)
        scroll.contentSize=CGSize(width:140,height:380)
        scroll.delegate=self
        scroll.panGestureRecognizer.addTarget(self,action:#selector(self.drag(_:)))
        precondition(scroll.stBeginTouch(CGPoint(x:40,y:95)))
        STClock.advance()
        scroll.stMoveTouch(CGPoint(x:40,y:65))
        precondition(scroll.contentOffset.y==30)
        STClock.advance()
        scroll.stMoveTouch(CGPoint(x:40,y:50))
        precondition(scroll.stEndTouch() && scroll.isDecelerating)
        let timer=Timer(timeInterval:0.1,target:self,selector:#selector(self.after(_:)),userInfo:nil,repeats:false)
        RunLoop.current.add(timer,forMode:.common)
        for _ in 0..<120 { STClock.advance() }
        precondition(scroll.contentOffset.y==280 && !timer.isValid)
        precondition(marks==["down","up","start","drag","timer","stop"])
    }
}
ListenerTest().run()
let root=UIViewController()
let nav=UINavigationController(rootViewController:root)
let window=UIWindow(frame:UIScreen.main.bounds)
window.rootViewController=nav
window.makeKeyAndVisible()
precondition(root.view.window === window)
let next=UIViewController()
nav.pushViewController(next,animated:true)
for _ in 0..<24 { STClock.advance() }
precondition(nav.topViewController===next && root.view.superview==nil)
precondition(nav.popViewController(animated:false)===next)
precondition(root.view.window === window && next.parent==nil)
"""

ROOT = Path(
    os.environ.get(
        "SHOWTIME_GRAPHICS_ROOT", Path.home() / ".local/opt/showtime-graphics-v1/usr"
    )
)
HAS_GRAPHICS = sys.platform == "linux" and any(
    (p / "include/pango-1.0/pango/pangocairo.h").is_file() for p in (ROOT, Path("/usr"))
)


class GraphicsTests(unittest.TestCase):
    def test_metadata_and_thumbnail(self):
        data = BytesIO()
        Image.new("RGB", (49, 20), "red").save(data, format="PNG")
        raw = data.getvalue()
        info = json.loads(swift_images.convert(raw, "info"))
        self.assertEqual(info["type"], "public.png")
        self.assertEqual(info["properties"]["PixelWidth"], 49)
        with Image.open(BytesIO(swift_images.convert(raw, "decode", size=14))) as im:
            self.assertEqual(im.size, (14, 6))
            self.assertEqual(im.getpixel((4, 2)), (255, 0, 0, 255))
        with self.assertRaises((ValueError, OSError)):
            swift_images.convert(b"bad", "info")

    def test_projection(self):
        matrix = graphics_cpu.inverse_projection(
            [2, 0, 0, 2, 1, -1, 0, 0, 1], 10, 10, 3
        )
        self.assertEqual(matrix, (0.5, 0, 3.5, 0, 0.5, 6.5, 0, 0))
        self.assertIsNone(
            graphics_cpu.inverse_projection([0, 0, 0, 0, 0, 0, 0, 0, 1], 0, 0, 1)
        )

    def test_graphics_import_detection(self):
        self.assertTrue(graphics_cpu.required("", {"Library": ["import CoreText"]}))
        self.assertFalse(
            graphics_cpu.required(
                "// import CoreText", {"Library": ["import Foundation"]}
            )
        )

    @unittest.skipUnless(HAS_GRAPHICS, "requires Linux with Pango and Cairo headers")
    def test_source_node(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(path), *args], text=True
                ).strip()

            url = "https://example.org/typography"
            git("init", "-q")
            git("remote", "add", "origin", url)
            (path / "Typeset.swift").write_text(SOURCE)
            git("add", "Typeset.swift")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=t@example.org",
                "commit",
                "-qm",
                "init",
            )
            repo = swift_cpu.Checkout(path, url, git("rev-parse", "HEAD"))
            host = path / "host.swift"
            host.write_text(HOST)
            swift_cpu.render(
                repo,
                {
                    "app": "Typography",
                    "lowerControls": True,
                    "repository": url,
                    "sources": ["Typeset.swift"],
                    "viewport": [140, 100],
                    "scale": 2,
                },
                path / "run",
                host,
                True,
            )
            with Image.open(path / "run/ui-sources/start.png") as im:
                self.assertEqual(im.getpixel((8, 160)), (0, 255, 0))
                self.assertEqual(im.getpixel((140, 110)), (255, 0, 0))
                self.assertEqual(im.getpixel((52, 94)), (255, 0, 0))
                self.assertEqual(im.getpixel((20, 92)), (255, 255, 255))
                self.assertLess(im.crop((0, 0, 180, 60)).getextrema()[0][0], 20)
            with Image.open(path / "run/ui-sources/mid.png") as im:
                self.assertEqual(im.getpixel((124, 166)), (0, 0, 255))
                self.assertEqual(im.getpixel((204, 166)), (255, 255, 255))
            with Image.open(path / "run/ui-sources/end.png") as im:
                self.assertEqual(im.getpixel((204, 166)), (0, 0, 255))
                self.assertEqual(im.getpixel((20, 70)), (255, 255, 255))
                r, g, b = im.getpixel((140, 70))
                self.assertLess(abs(r - b), 5)
                self.assertEqual(g, 0)

    @unittest.skipUnless(HAS_GRAPHICS, "requires Linux with Pango and Cairo headers")
    def test_safe_area_lifecycle_and_transition(self):
        host_code = """
final class SafeProbeView: UIView {
    var insetChanges = 0
    override func safeAreaInsetsDidChange() {
        super.safeAreaInsetsDidChange()
        insetChanges += 1
    }
}
final class SafeProbeController: UIViewController {
    let content = SafeProbeView()
    var safeChanges = 0
    var traitChanges = 0
    var transitions: [(CGSize, Double)] = []
    override func loadView() {
        let v = UIView(frame: CGRect(x: 0, y: 0, width: 390, height: 844))
        v.backgroundColor = .white
        let red = UIView(frame: CGRect(x: 20, y: 20, width: 60, height: 60))
        red.backgroundColor = .red
        v.addSubview(red)
        let blue = UIView(frame: CGRect(x: 260, y: 700, width: 80, height: 80))
        blue.backgroundColor = .blue
        v.addSubview(blue)
        view = v
        v.addSubview(content)
    }
    override func viewDidLoad() {
        super.viewDidLoad()
        content.frame = view.bounds
    }
    override func viewSafeAreaInsetsDidChange() {
        super.viewSafeAreaInsetsDidChange()
        safeChanges += 1
    }
    override func traitCollectionDidChange(_ previousTraitCollection: UITraitCollection?) {
        super.traitCollectionDidChange(previousTraitCollection)
        traitChanges += 1
    }
    override func viewWillTransition(to size: CGSize, with coordinator: UIViewControllerTransitionCoordinator) {
        super.viewWillTransition(to: size, with: coordinator)
        transitions.append((size, coordinator.transitionDuration))
    }
}
let window = UIWindow(frame: CGRect(x: 0, y: 0, width: 390, height: 844))
window.backgroundColor = .white
let root = SafeProbeController()
let child = SafeProbeController()
window.rootViewController = root
root.addChild(child)
child.view.frame = root.view.bounds
root.view.addSubview(child.view)
window.makeKeyAndVisible()
window.safeAreaInsets = UIEdgeInsets(top: 59, left: 0, bottom: 34, right: 0)
window.layoutIfNeeded()
let portrait = UIEdgeInsets(top: 59, left: 0, bottom: 34, right: 0)
precondition(window.safeAreaInsets == portrait)
precondition(root.view.safeAreaInsets == portrait)
precondition(root.content.safeAreaInsets == portrait)
precondition(child.view.safeAreaInsets == portrait)
precondition(child.content.safeAreaInsets == portrait)
precondition(root.view.safeAreaLayoutGuide.layoutFrame == CGRect(x: 0, y: 59, width: 390, height: 751))
precondition(root.safeChanges > 0 && root.content.insetChanges > 0)
precondition(child.safeChanges > 0 && child.content.insetChanges > 0)
let beforeRoot = root.safeChanges
let beforeChild = child.safeChanges
root.additionalSafeAreaInsets = UIEdgeInsets(top: 10, left: 5, bottom: 6, right: 7)
window.layoutIfNeeded()
let extra = UIEdgeInsets(top: 69, left: 5, bottom: 40, right: 7)
precondition(root.view.safeAreaInsets == extra)
precondition(root.content.safeAreaInsets == extra)
precondition(child.view.safeAreaInsets == extra)
precondition(root.safeChanges > beforeRoot && child.safeChanges > beforeChild)
precondition(root.view.safeAreaLayoutGuide.layoutFrame == CGRect(x: 5, y: 69, width: 378, height: 735))
root.additionalSafeAreaInsets = .zero
window.layoutIfNeeded()
precondition(root.view.safeAreaInsets == portrait)
let traitBefore = root.traitChanges + child.traitChanges
window._update(toInterfaceOrientation: Int32(UIInterfaceOrientation.landscapeLeft.rawValue), duration: 0.25, force: true)
precondition(window.bounds.size == CGSize(width: 844, height: 390))
precondition(root.transitions.count == 1 && root.transitions[0].0 == CGSize(width: 844, height: 390))
precondition(abs(root.transitions[0].1 - 0.25) < 0.0001)
precondition(child.transitions.count == 1 && child.transitions[0].0 == CGSize(width: 844, height: 390))
precondition(root.traitChanges + child.traitChanges > traitBefore)
root.content.frame = root.view.bounds
child.view.frame = root.view.bounds
child.content.frame = child.view.bounds
window.layoutIfNeeded()
let landscape = UIEdgeInsets(top: 0, left: 59, bottom: 21, right: 59)
window.safeAreaInsets = landscape
window.layoutIfNeeded()
precondition(root.view.safeAreaInsets == landscape)
precondition(root.content.safeAreaInsets == landscape)
precondition(child.view.safeAreaInsets == landscape)
stSample("done", window)
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(path), *args], text=True
                ).strip()

            url = "https://example.org/safe-area"
            git("init", "-q")
            git("remote", "add", "origin", url)
            (path / "Marker.swift").write_text("enum SafeAreaMarker {}\n")
            git("add", "Marker.swift")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=t@example.org",
                "commit",
                "-qm",
                "init",
            )
            repo = swift_cpu.Checkout(path, url, git("rev-parse", "HEAD"))
            host = path / "host.swift"
            host.write_text(host_code)
            swift_cpu.render(
                repo,
                {
                    "app": "SafeArea",
                    "graphics": True,
                    "repository": url,
                    "sources": ["Marker.swift"],
                    "viewport": [844, 390],
                    "scale": 1,
                },
                path / "run",
                host,
                True,
            )
            output = json.loads((path / "run/ui-sources/layout.json").read_text())
            self.assertIn("frames", output)
            self.assertIn("done", output["frames"])

    @unittest.skipUnless(
        importlib.util.find_spec("resvg_py"), "resvg-py required for SVG assets"
    )
    def test_svg_with_doctype(self):
        svg = b"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">
<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">
<path d="M4 4h16v16H4z" fill="#ff0000"/></svg>"""
        import source_art

        self.assertIn("<!DOCTYPE svg", source_art.validate_svg(svg))
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            used = {}
            with patch.object(source_art, "blob", return_value=svg):
                graphics_cpu.prepare_assets(
                    None, {"assets": {"Chevron": "assets/chevron.svg"}}, folder, used, 1
                )
            mapping = json.loads((folder / "graphics-assets.json").read_text())
            self.assertEqual(mapping["Chevron"]["scale"], 1)
            self.assertEqual(
                used["assets/chevron.svg"], hashlib.sha256(svg).hexdigest()
            )
            with Image.open(folder / mapping["Chevron"]["path"]) as im:
                self.assertEqual(im.size, (24, 24))
                self.assertEqual(im.getpixel((12, 12))[:3], (255, 0, 0))
        entity = b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"></svg>'
        with self.assertRaises(ValueError):
            source_art.validate_svg(entity)
