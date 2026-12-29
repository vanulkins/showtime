import json
import os
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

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
