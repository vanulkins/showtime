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
import objc_cpu
import swift_cpu

PREFIX = Path(
    os.environ.get("SHOWTIME_OBJC_PREFIX", Path.home() / ".local/opt/showtime-objc-v1")
)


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

CONTROL = """
#import <AsyncDisplayKit/ASDisplayNode.h>
@interface Counter : ASDisplayNode
@property NSInteger count;
@end
@implementation Counter
- (instancetype)init {
    if ((self = [super init])) {
        self.frame = CGRectMake(0,0,100,200);
        ASDisplayNode *child = [[ASDisplayNode alloc] initWithViewBlock:^{ return [UIButton new]; }];
        UIButton *button = (UIButton *)child.view;
        button.backgroundColor = UIColor.redColor;
        [button addTarget:self action:@selector(pressed:) forControlEvents:UIControlEventTouchUpInside];
        [self addSubnode:child];
    }
    return self;
}
- (void)layout { self.subnodes.firstObject.frame = CGRectMake(10,10,80,40); }
- (void)pressed:(UIButton *)sender {
    self.count++;
    sender.backgroundColor = UIColor.blueColor;
}
@end
"""

HOST = """
import Controls
import Accelerate
import CoreMedia
var pixels: CVPixelBuffer?
precondition(CVPixelBufferCreate(nil,2,3,kCVPixelFormatType_32ARGB,nil,&pixels) == 0)
precondition(CVPixelBufferLockBaseAddress(pixels!,[]) == 0)
precondition(CVPixelBufferGetBytesPerRow(pixels!) == 8)
CVPixelBufferGetBaseAddress(pixels!)!.storeBytes(of: UInt8(37),as: UInt8.self)
precondition(CVPixelBufferUnlockBaseAddress(pixels!,[]) == 0)
var format: CMVideoFormatDescription?
CMVideoFormatDescriptionCreateForImageBuffer(allocator:nil,imageBuffer:pixels!,formatDescriptionOut:&format)
let tick = CMTimeMake(value:1,timescale:60)
var timing = CMSampleTimingInfo(duration:tick,presentationTimeStamp:tick,decodeTimeStamp:tick)
var sample: CMSampleBuffer?
CMSampleBufferCreateForImageBuffer(allocator:nil,imageBuffer:pixels!,dataReady:true,makeDataReadyCallback:nil,refcon:nil,formatDescription:format!,sampleTiming:&timing,sampleBufferOut:&sample)
pixels = nil
precondition(CVPixelBufferGetBaseAddress(sample!.imageBuffer)!.load(as:UInt8.self) == 37)
var bytes: [UInt8] = [0,32,64,128,88,1,2,3,0,99]
bytes.withUnsafeMutableBytes { raw in
    var buffer = vImage_Buffer(data: raw.baseAddress, height: 2, width: 1, rowBytes: 5)
    let map: [UInt8] = [3,2,1,0]
    precondition(vImagePermuteChannels_ARGB8888(&buffer,&buffer,map,16) == 0)
    precondition(vImageUnpremultiplyData_ARGB8888(&buffer,&buffer,16) == 0)
}
precondition(bytes == [128,128,64,0,88,0,0,0,0,99])
let object = STObject("Counter")
try stSample("before", object)
let link = CADisplayLink(handler:{ link in
    precondition(object.tap(CGPoint(x:20,y:20)))
    link.invalidate()
})
link.add(to:.main,forMode:.common)
link.isPaused = true
STClock.advance()
let initial = try object.get("count") as! Int
precondition(initial == 0)
link.isPaused = false
STClock.advance()
STClock.advance()
let count = try object.get("count") as! Int
precondition(count == 1)
try stSample("after", object)
"""


class NativeControlTest(unittest.TestCase):
    @unittest.skipUnless(
        sys.platform == "linux"
        and (PREFIX / "include/Foundation/Foundation.h").exists(),
        "requires GNUstep with libobjc2",
    )
    def test_control(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(path), *args], text=True
                ).strip()

            git("init", "-q")
            url = "https://example.org/controls"
            git("remote", "add", "origin", url)
            (path / "Control.m").write_text(CONTROL)
            git("add", "Control.m")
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
            (path / "Control.m").write_text("#error Uncommitted source")
            host = path / "host.swift"
            host.write_text(HOST)
            spec = {
                "app": "Control",
                "repository": url,
                "viewport": [100, 200],
                "scale": 1,
                "sources": [],
                "objectiveC": {"Controls": {"files": ["Control.m"]}},
            }
            swift_cpu.render(repo, spec, path / "run", host, True)
            for name, color in [("before", (255, 0, 0)), ("after", (0, 0, 255))]:
                with Image.open(path / "run/ui-sources" / (name + ".png")) as im:
                    self.assertEqual(im.getpixel((20, 20)), color)

    @unittest.skipUnless(
        sys.platform == "linux"
        and (PREFIX / "include/Foundation/Foundation.h").exists(),
        "requires GNUstep with libobjc2",
    )
    def test_closed_enum_header_import(self):
        header = """#import <Foundation/Foundation.h>
typedef NS_CLOSED_ENUM(uint8_t, TLFieldKind) {
    TLFieldKindInt32 = 0,
    TLFieldKindInt64 = 1
};
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(path), *args], text=True
                ).strip()

            git("init", "-q")
            url = "https://example.org/fields"
            git("remote", "add", "origin", url)
            (path / "TLField.h").write_text(header)
            git("add", "TLField.h")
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
            folder = path / "native"
            folder.mkdir()
            hashes = {}
            modules = {
                "Fields": {
                    "files": ["TLField.h"],
                    "imports": ["TLField.h"],
                    "include": ["."],
                    "autoExport": True,
                }
            }
            objc_cpu.build(repo, modules, folder, hashes, dict(os.environ))
            report = json.loads((folder / "objc-exports.json").read_text())
            self.assertIn("Fields", report)
            self.assertEqual(hashes["TLField.h"], repo.blobs["TLField.h"][0])

    @unittest.skipUnless(
        sys.platform == "linux"
        and (PREFIX / "include/Foundation/Foundation.h").exists()
        and c_compiler()
        and shutil.which("ar"),
        "requires GNUstep with libobjc2 and a C archiver",
    )
    def test_prebuilt_static_library(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(path), *args], text=True
                ).strip()

            (path / "fixture.c").write_text(
                "int st_static_probe_value(void) { return 42; }\n"
            )
            (path / "static_fixture.h").write_text(
                "#ifdef __cplusplus\nextern \"C\" {\n#endif\n"
                "int st_static_probe_value(void);\n"
                "#ifdef __cplusplus\n}\n#endif\n"
            )
            obj = path / "fixture.o"
            archive = path / "libfixture.a"
            subprocess.check_call(
                [c_compiler(), "-c", str(path / "fixture.c"), "-o", str(obj)]
            )
            subprocess.check_call(["ar", "rcs", str(archive), str(obj)])
            git("init", "-q")
            url = "https://example.org/static-probe"
            git("remote", "add", "origin", url)
            (path / "StaticProbe.h").write_text("""#import <Foundation/Foundation.h>
@interface StaticProbe : NSObject
@property (nonatomic, readonly) int value;
@end
""")
            (path / "StaticProbe.mm").write_text("""#import "StaticProbe.h"
#include "static_fixture.h"
@implementation StaticProbe
- (int)value { return st_static_probe_value(); }
@end
""")
            git("add", "StaticProbe.h", "StaticProbe.mm")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=t@example.org",
                "commit",
                "-qm",
                "Probe",
            )
            repo = swift_cpu.Checkout(path, url, git("rev-parse", "HEAD"))
            host = path / "host.swift"
            host.write_text("""
import Probe
let object = STObject("StaticProbe")
let value = try object.get("value") as! Int
let root = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
root.backgroundColor = .white
let box = UIView(frame: CGRect(x: 1, y: 1, width: 8, height: 8))
box.backgroundColor = value == 42 ? .red : .blue
root.addSubview(box)
stSample("linked", root)
""")
            spec = {
                "app": "StaticProbe",
                "repository": url,
                "viewport": [10, 10],
                "scale": 1,
                "sources": [],
                "objectiveC": {
                    "Probe": {
                        "files": ["StaticProbe.h", "StaticProbe.mm"],
                        "imports": ["StaticProbe.h"],
                        "include": ["."],
                        "autoExport": True,
                    }
                },
                "staticLibraries": [
                    {
                        "name": "fixture",
                        "archive": str(archive),
                        "includes": [str(path)],
                    }
                ],
            }
            swift_cpu.render(repo, spec, path / "run", host, True)
            output = json.loads((path / "run/ui-sources/layout.json").read_text())
            self.assertIn("linked", output["frames"])
            with Image.open(path / "run/ui-sources/linked.png") as im:
                self.assertEqual(im.getpixel((5, 5))[:3], (255, 0, 0))

    @unittest.skipUnless(
        sys.platform == "linux"
        and (PREFIX / "include/Foundation/Foundation.h").exists(),
        "requires GNUstep with libobjc2",
    )
    def test_typed_class_enum_and_container_args(self):
        header = """#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
typedef NS_ENUM(int32_t, TypedProbeMode) {
    TypedProbeModeFirst = 1,
    TypedProbeModeSecond = 2
};
@interface TypedProbe : NSObject
@property (nonatomic, readonly) int32_t frameCount;
@property (nonatomic, readonly) int32_t frameRate;
@property (nonatomic, readonly) double duration;
@property (nonatomic, readonly) CGSize dimensions;
- (instancetype _Nullable)initWithData:(NSData * _Nonnull)data
                                  mode:(TypedProbeMode)mode
                               options:(NSDictionary * _Nullable)options;
- (void)renderFrameWithIndex:(int32_t)index
                        into:(uint8_t * _Nonnull)buffer
                       width:(int32_t)width
                      height:(int32_t)height
                 bytesPerRow:(int32_t)bytesPerRow;
@end
"""
        source = """#import "TypedProbe.h"
@implementation TypedProbe {
    NSData *_data;
    TypedProbeMode _mode;
    NSDictionary *_options;
}
- (instancetype)initWithData:(NSData *)data mode:(TypedProbeMode)mode options:(NSDictionary *)options {
    self = [super init];
    if (self) {
        _data = [data copy];
        _mode = mode;
        _options = [options copy];
    }
    return self;
}
- (int32_t)frameCount {
    int32_t extra = 0;
    if (_options != nil) {
        extra += 100;
        id key = _options.allKeys.firstObject;
        id value = key ? _options[key] : nil;
        if ([key isKindOfClass:[NSNumber class]] && [key unsignedIntValue] == 0xFFFF0000u
            && [value isKindOfClass:[NSNumber class]] && [value unsignedIntValue] == 0xFF00FF00u) {
            extra += 1000;
        }
    }
    return (int32_t)_data.length + (_mode == TypedProbeModeSecond ? 10 : 0) + extra;
}
- (int32_t)frameRate { return _mode == TypedProbeModeSecond ? 2 : 1; }
- (double)duration { return _mode == TypedProbeModeSecond ? 2.5 : 1.5; }
- (CGSize)dimensions { return CGSizeMake(24.0, 48.0); }
- (void)renderFrameWithIndex:(int32_t)index into:(uint8_t *)buffer width:(int32_t)width height:(int32_t)height bytesPerRow:(int32_t)bytesPerRow {
    for (int32_t i = 0; i < width; i++) {
        buffer[i] = (uint8_t)(index + i);
    }
}
@end
"""
        host = """
import Probe
protocol ProbeLike: AnyObject {
    var frameCount: Int32 { get }
    var frameRate: Int32 { get }
    var duration: Double { get }
    var dimensions: CGSize { get }
    func renderFrame(with index: Int32, into buffer: UnsafeMutablePointer<UInt8>, width: Int32, height: Int32, bytesPerRow: Int32)
}
extension TypedProbe: ProbeLike {}
let data = Data([1, 2, 3, 4])
let options: [AnyHashable: Any] = [AnyHashable(UInt32(0xFFFF0000)): UInt32(0xFF00FF00)]
guard let probe = TypedProbe(data: data, mode: .second, options: options) else {
    preconditionFailure("typed initializer returned nil")
}
precondition(probe.frameCount == 1114)
precondition(probe.frameRate == 2)
precondition(probe.duration == 2.5)
precondition(probe.dimensions == CGSize(width: 24, height: 48))
var buffer = [UInt8](repeating: 0, count: 4)
probe.renderFrame(with: 3, into: &buffer, width: 4, height: 2, bytesPerRow: 4)
precondition(buffer == [3, 4, 5, 6])
let root = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
root.backgroundColor = .white
let box = UIView(frame: CGRect(x: 1, y: 1, width: 8, height: 8))
box.backgroundColor = buffer[0] == 3 ? .red : .blue
root.addSubview(box)
stSample("typed", root)
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(path), *args], text=True
                ).strip()

            git("init", "-q")
            url = "https://example.org/typed-probe"
            git("remote", "add", "origin", url)
            (path / "TypedProbe.h").write_text(header)
            (path / "TypedProbe.m").write_text(source)
            git("add", "TypedProbe.h", "TypedProbe.m")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=t@example.org",
                "commit",
                "-qm",
                "Probe",
            )
            repo = swift_cpu.Checkout(path, url, git("rev-parse", "HEAD"))
            host_path = path / "host.swift"
            host_path.write_text(host)
            spec = {
                "app": "TypedProbe",
                "repository": url,
                "viewport": [10, 10],
                "scale": 1,
                "graphics": True,
                "sources": [],
                "objectiveC": {
                    "Probe": {
                        "files": ["TypedProbe.h", "TypedProbe.m"],
                        "imports": ["TypedProbe.h"],
                        "include": ["."],
                        "autoExport": True,
                    }
                },
            }
            swift_cpu.render(repo, spec, path / "run", host_path, True)
            output = json.loads((path / "run/ui-sources/layout.json").read_text())
            self.assertIn("typed", output["frames"])
            with Image.open(path / "run/ui-sources/typed.png") as im:
                self.assertEqual(im.getpixel((5, 5))[:3], (255, 0, 0))

    @unittest.skipUnless(
        sys.platform == "linux"
        and (PREFIX / "include/Foundation/Foundation.h").exists(),
        "requires GNUstep with libobjc2",
    )
    def test_returned_class_is_emitted_without_explicit_reference(self):
        header = """#import <Foundation/Foundation.h>
@interface ProbeMeta : NSObject
@property (nonatomic, strong, readonly) NSString * _Nonnull label;
- (instancetype _Nonnull)initWithLabel:(NSString * _Nonnull)label;
@end
@interface ProbeValue : NSObject
@property (nonatomic, strong, readonly) NSString * _Nonnull text;
@property (nonatomic, strong, readonly) ProbeMeta * _Nonnull meta;
- (instancetype _Nonnull)initWithText:(NSString * _Nonnull)text
                                 meta:(ProbeMeta * _Nonnull)meta;
@end
@interface ProbeHolder : NSObject
- (instancetype)init;
@end
ProbeValue * _Nonnull ProbeHolderFetch(ProbeHolder * _Nonnull self)
    __attribute__((__swift_name__("ProbeHolder.fetch(self:)")));
"""
        source = """#import "Probe.h"
@implementation ProbeMeta
- (instancetype)initWithLabel:(NSString *)label {
    self = [super init];
    if (self) {
        _label = [label copy];
    }
    return self;
}
@end
@implementation ProbeValue
- (instancetype)initWithText:(NSString *)text meta:(ProbeMeta *)meta {
    self = [super init];
    if (self) {
        _text = [text copy];
        _meta = meta;
    }
    return self;
}
@end
@implementation ProbeHolder
@end
ProbeValue *ProbeHolderFetch(ProbeHolder *self) {
    ProbeMeta *meta = [[ProbeMeta alloc] initWithLabel:@"meta"];
    return [[ProbeValue alloc] initWithText:@"value" meta:meta];
}
"""
        host = """
import Probe
let holder = ProbeHolder()
let value = holder.fetch()
precondition(value.text == "value")
precondition(value.meta.label == "meta")
let root = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 10))
root.backgroundColor = .white
let box = UIView(frame: CGRect(x: 1, y: 1, width: 8, height: 8))
box.backgroundColor = value.meta.label == "meta" ? .red : .blue
root.addSubview(box)
stSample("returned", root)
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(path), *args], text=True
                ).strip()

            git("init", "-q")
            url = "https://example.org/returned-probe"
            git("remote", "add", "origin", url)
            (path / "Probe.h").write_text(header)
            (path / "Probe.m").write_text(source)
            git("add", "Probe.h", "Probe.m")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=t@example.org",
                "commit",
                "-qm",
                "Probe",
            )
            repo = swift_cpu.Checkout(path, url, git("rev-parse", "HEAD"))
            host_path = path / "host.swift"
            host_path.write_text(host)
            spec = {
                "app": "ReturnedProbe",
                "repository": url,
                "viewport": [10, 10],
                "scale": 1,
                "graphics": True,
                "sources": [],
                "objectiveC": {
                    "Probe": {
                        "files": ["Probe.h", "Probe.m"],
                        "imports": ["Probe.h"],
                        "include": ["."],
                        "autoExport": True,
                    }
                },
            }
            swift_cpu.render(repo, spec, path / "run", host_path, True)
            with Image.open(path / "run/ui-sources/returned.png") as im:
                self.assertEqual(im.getpixel((5, 5))[:3], (255, 0, 0))
