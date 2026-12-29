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
