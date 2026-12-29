@_exported import Foundation
@_exported import CoreFoundation
@_exported import CoreGraphics
import STGraphics

public let kCTForegroundColorFromContextAttributeName = "CTForegroundColorFromContext"
public let kCTFontAttributeName = "NSFont"
public let kCTForegroundColorAttributeName = "NSColor"
public let kCTKernAttributeName = "NSKern"

public protocol STForeground {
    var cgColor: CGColor { get }
}

private enum Faces {
    static let configured: [String:String] = {
        var registered: [String:String] = [:]
        func register(_ path:String) -> String? {
            var name = [CChar](repeating:0,count:1024)
            guard st_font_register(path,&name,1024) != 0 else { return nil }
            return String(cString:name)
        }
        if let root = ProcessInfo.processInfo.environment["ST_FONTS_PATH"], !root.isEmpty {
            for file in ["dejavu/DejaVuSans.ttf","dejavu/DejaVuSans-Bold.ttf","noto/NotoColorEmoji.ttf"] {
                _ = register(root + "/" + file)
            }
        }
        if let data = try? Data(contentsOf:URL(fileURLWithPath:"metrics.json")),
           let config = (try? JSONSerialization.jsonObject(with:data)) as? [Any], config.count == 3 {
            if let fallback = config[1] as? String { registered["fallback"] = register(fallback) }
            for (key,value) in config[2] as? [String:String] ?? [:] {
                guard let name = register(value) else { preconditionFailure("Cannot load selected font: " + key) }
                registered[key] = name
            }
        }
        return registered
    }()
}

public final class CTFont: Hashable, NSCopying {
    public struct Width:RawRepresentable,Hashable {
        public let rawValue:CGFloat
        public init(rawValue:CGFloat) { self.rawValue=rawValue }
        public static let standard=Self(rawValue:0)
        public static let condensed=Self(rawValue: -0.5)
        public static let compressed=Self(rawValue: -0.6)
        public static let expanded=Self(rawValue:0.5)
    }
    public enum Weight: String, CaseIterable {
        case ultraLight = "UltraLight", thin = "Thin", light = "Light", regular = "Regular"
        case medium = "Medium", semibold = "SemiBold", bold = "Bold", heavy = "Heavy", black = "Black"
        var css: Int32 { Int32((Self.allCases.firstIndex(of:self)! + 1) * 100) }
    }
    public let pointSize: CGFloat
    public let weight: Weight
    public let familyName: String
    public let fontName: String
    public let italic: Bool
    public init(pointSize:CGFloat, weight:Weight = .regular, family:String? = nil, italic:Bool = false) {
        let faces = Faces.configured
        self.pointSize = pointSize
        self.weight = weight
        self.italic = italic
        familyName = family ?? faces[weight.rawValue] ?? faces["Regular"] ?? faces["fallback"] ?? "sans-serif"
        fontName = familyName.replacingOccurrences(of:" ",with:"") + "-" + weight.rawValue + (italic ? "Italic" : "")
    }
    public convenience init?(name:String,size:CGFloat) {
        let fields = name.split(separator:"-",maxSplits:1)
        guard let family = fields.first else { return nil }
        self.init(pointSize:size,weight:Weight(rawValue:String(fields.last!)) ?? .regular,
                  family:Faces.configured[name] ?? String(family),italic:name.hasSuffix("Italic"))
    }
    public func copy(with zone: NSZone? = nil) -> Any { self }
    public func hash(into hasher:inout Hasher) { hasher.combine(fontName); hasher.combine(pointSize) }
    public static func == (lhs:CTFont,rhs:CTFont) -> Bool { lhs.isEqual(rhs) }
    public func isEqual(_ obj: Any?) -> Bool {
        guard let rhs = obj as? CTFont else { return false }
        return fontName == rhs.fontName && pointSize == rhs.pointSize
    }
    public static func systemFont(ofSize size:CGFloat, weight:Weight = .regular) -> CTFont { CTFont(pointSize:size,weight:weight) }
    public static func boldSystemFont(ofSize size:CGFloat) -> CTFont { systemFont(ofSize:size,weight:.bold) }
    public static func italicSystemFont(ofSize size:CGFloat) -> CTFont { CTFont(pointSize:size,italic:true) }
    public static func monospacedSystemFont(ofSize size:CGFloat, weight:Weight) -> CTFont { CTFont(pointSize:size,weight:weight,family:"monospace") }
    public func withSize(_ size:CGFloat) -> CTFont { CTFont(pointSize:size,weight:weight,family:familyName,italic:italic) }
    private lazy var metrics: STLineInfo = {
        let attr = NSAttributedString(string:"Hg",attributes:[.init("NSFont"):self])
        return Shaping(attr).info
    }()
    public var ascender: CGFloat { metrics.ascent }
    public var descender: CGFloat { -metrics.descent }
    public var leading: CGFloat { 0 }
    public var lineHeight: CGFloat { ascender - descender + leading }
}
public func CTFontGetAscent(_ f:CTFont) -> CGFloat { f.ascender }
public func CTFontGetDescent(_ f:CTFont) -> CGFloat { -f.descender }
public func CTFontGetLeading(_ f:CTFont) -> CGFloat { f.leading }
public func CTFontGetSize(_ f:CTFont) -> CGFloat { f.pointSize }

/// Core Text uses UTF-16 indices, while Pango clusters use UTF-8 byte offsets.
/// Store both directions once per shaped line, including the final caret.
private struct Indices {
    var byte: [Int32] = []
    var unit: [Int] = []
    init(_ text:String) {
        byte.reserveCapacity(text.utf16.count+1)
        unit.reserveCapacity(text.utf8.count+1)
        for scalar in text.unicodeScalars {
            let at = byte.count
            let pos = Int32(unit.count)
            for _ in scalar.utf16 { byte.append(pos) }
            for _ in scalar.utf8 { unit.append(at) }
        }
        byte.append(Int32(unit.count))
        unit.append(byte.count-1)
    }
}

private final class Shaping {
    let source: NSAttributedString
    let handle: OpaquePointer
    let indices: Indices
    let info: STLineInfo
    init(_ value:NSAttributedString, wrap:Double = -1) {
        _ = Faces.configured
        source = value
        var str = value.string.replacingOccurrences(of:"\u{0}",with:"\u{2060}")
        if wrap < 0 {
            str = str.replacingOccurrences(of:"\r",with:"\u{2060}").replacingOccurrences(of:"\n",with:"\u{2060}")
        }
        let map = Indices(str)
        indices = map
        let ptr = st_text_create(str,Int32(str.utf8.count))!
        handle = ptr
        value.enumerateAttributes(in:NSRange(location:0,length:value.length)) { attrs,range,_ in
            let f = attrs[.init("NSFont")] as? CTFont ?? CTFont.systemFont(ofSize:12)
            let kern = (attrs[.init("NSKern")] as? NSNumber)?.doubleValue ?? 0
            let rise = (attrs[.init("NSBaselineOffset")] as? NSNumber)?.doubleValue ?? 0
            st_text_style(ptr,map.byte[range.location],map.byte[NSMaxRange(range)],
                          f.familyName,f.pointSize,f.weight.css,f.italic ? 1 : 0,kern,rise)
        }
        info = st_text_shape(ptr,wrap)
    }
    deinit { st_text_release(handle) }
    func unit(_ byte:Int32) -> Int { indices.unit[Int(byte)] }
}

public enum CTLineTruncationType { case start, end, middle }
public struct CTRunStatus: OptionSet {
    public let rawValue: UInt32
    public init(rawValue:UInt32) { self.rawValue = rawValue }
    public static let rightToLeft = Self(rawValue:1)
    public static let nonMonotonic = Self(rawValue:2)
    public static let hasNonIdentityMatrix = Self(rawValue:4)
}

public final class CTTypesetter {
    fileprivate let value: NSAttributedString
    fileprivate init(_ value:NSAttributedString) { self.value = value.copy() as! NSAttributedString }
}
public final class CTLine: NSObject {
    fileprivate let shape: Shaping
    fileprivate let range: CFRange
    fileprivate let positions: [Int]
    fileprivate let runs: [CTRun]
    fileprivate init(_ value:NSAttributedString, start:Int = 0, indices:[Int]? = nil, originalLength:Int? = nil) {
        let s = Shaping(value)
        let mapping = indices ?? Array(start...(start+value.length))
        positions = mapping
        shape = s
        range = CFRange(location:start,length:originalLength ?? value.length)
        runs = (0..<s.info.runs).map { CTRun(s,$0,mapping) }
    }
    fileprivate func local(_ index:Int) -> Int {
        let direct = index - range.location
        if direct >= 0 && direct < positions.count && positions[direct] == index { return direct }
        var lo = 0, hi = positions.count-1
        while lo < hi {
            let mid = (lo+hi)/2
            if positions[mid] < index { lo = mid+1 } else { hi = mid }
        }
        return lo
    }
}
public final class CTRun: NSObject {
    fileprivate let shape: Shaping
    fileprivate let id: Int32
    fileprivate let attributes: NSDictionary
    fileprivate let range: CFRange
    fileprivate let status: CTRunStatus
    fileprivate let glyphs: [STGlyph]
    fileprivate let indices: [Int]
    fileprivate init(_ s:Shaping,_ id:Int32,_ mapping:[Int]) {
        self.id = id
        shape = s
        let run = st_text_run(s.handle,id)
        let start = s.unit(run.start), end = s.unit(run.start+run.length)
        let length = end > start ? mapping[end-1]-mapping[start]+1 : 0
        range = CFRange(location:mapping[start],length:length)
        status = run.rtl != 0 ? .rightToLeft : []
        var attrs: [String:Any] = [:]
        if start < s.source.length {
            for (key,value) in s.source.attributes(at:start,effectiveRange:nil) { attrs[key.rawValue] = value }
        }
        if let family = run.family {
            let resolved = String(cString:family)
            let requested = attrs["NSFont"] as? CTFont ?? CTFont.systemFont(ofSize:12)
            if resolved != requested.familyName || attrs["NSFont"] == nil {
                attrs["NSFont"] = CTFont(pointSize:requested.pointSize,weight:requested.weight,family:resolved,italic:requested.italic)
            }
        }
        attributes = attrs as NSDictionary
        var g = [STGlyph](repeating:STGlyph(),count:Int(run.count))
        st_text_glyphs(s.handle,id,&g)
        glyphs = g
        indices = g.map { mapping[s.unit($0.byteIndex)] }
    }
    fileprivate func span(_ r:CFRange) -> Range<Int> {
        let begin = min(max(0,r.location),glyphs.count)
        let length = r.length == 0 ? glyphs.count-begin : min(glyphs.count-begin,max(0,r.length))
        return begin..<(begin+length)
    }
}

public func CTTypesetterCreateWithAttributedString(_ string:NSAttributedString) -> CTTypesetter { CTTypesetter(string) }
public func CTTypesetterSuggestLineBreak(_ typesetter:CTTypesetter,_ start:CFIndex,_ width:Double) -> CFIndex {
    let value = typesetter.value
    guard start >= 0, start < value.length else { return 0 }
    let remaining = NSRange(location:start,length:value.length-start)
    let paragraph = (value.string as NSString).lineRange(for:NSRange(location:start,length:0))
    let selected = NSIntersectionRange(remaining,paragraph)
    let slice = value.attributedSubstring(from:selected)
    let shape = Shaping(slice,wrap:max(0,width))
    return shape.unit(shape.info.lineBytes)
}
public func CTTypesetterCreateLine(_ typesetter:CTTypesetter,_ r:CFRange) -> CTLine {
    CTTypesetterCreateLineWithOffset(typesetter,r,0)
}
public func CTTypesetterCreateLineWithOffset(_ typesetter:CTTypesetter,_ r:CFRange,_ offset:Double) -> CTLine {
    let range = NSRange(location:r.location,length:r.length)
    let slice = typesetter.value.attributedSubstring(from:range)
    return CTLine(slice,start:r.location)
}
public func CTLineCreateWithAttributedString(_ value:NSAttributedString) -> CTLine {
    CTLine(value.copy() as! NSAttributedString)
}
public func CTLineGetGlyphRuns(_ l:CTLine) -> [AnyObject] { l.runs }
public func CTLineGetGlyphCount(_ l:CTLine) -> CFIndex { l.runs.reduce(0) { $0 + $1.glyphs.count } }
public func CTLineGetStringRange(_ l:CTLine) -> CFRange { l.range }
@discardableResult public func CTLineGetTypographicBounds(_ l:CTLine,_ ascent:UnsafeMutablePointer<CGFloat>?,
 _ descent:UnsafeMutablePointer<CGFloat>?,_ leading:UnsafeMutablePointer<CGFloat>?) -> Double {
    ascent?.pointee = l.shape.info.ascent
    descent?.pointee = l.shape.info.descent
    leading?.pointee = 0
    return l.shape.info.width
}
@discardableResult public func CTLineGetOffsetForStringIndex(_ l:CTLine,_ index:CFIndex,_ other:UnsafeMutablePointer<CGFloat>?) -> CGFloat {
    var secondary = 0.0
    let x = st_text_cursor(l.shape.handle,l.shape.indices.byte[l.local(index)],&secondary)
    other?.pointee = secondary
    return x
}
public func CTLineGetStringIndexForPosition(_ l:CTLine,_ p:CGPoint) -> CFIndex {
    l.positions[l.shape.unit(st_text_index(l.shape.handle,p.x))]
}
public func CTLineGetTrailingWhitespaceWidth(_ l:CTLine) -> Double {
    let text = l.shape.source.string
    var i = text.utf16.count
    for ch in text.reversed() {
        if !ch.isWhitespace { break }
        i -= ch.utf16.count
    }
    guard i < text.utf16.count else { return 0 }
    let handle = l.shape.handle
    return abs(st_text_cursor(handle,l.shape.indices.byte[i],nil)-st_text_cursor(handle,l.shape.indices.byte.last!,nil))
}
public func CTRunGetGlyphCount(_ r:CTRun) -> CFIndex { r.glyphs.count }
public func CTRunGetStringRange(_ r:CTRun) -> CFRange { r.range }
public func CTRunGetAttributes(_ r:CTRun) -> NSDictionary { r.attributes }
public func CTRunGetStatus(_ r:CTRun) -> CTRunStatus { r.status }
public func CTRunGetAdvances(_ r:CTRun,_ range:CFRange,_ dest:UnsafeMutablePointer<CGSize>) {
    for (out,i) in r.span(range).enumerated() { dest[out] = CGSize(width:r.glyphs[i].advance,height:0) }
}
public func CTRunGetPositions(_ r:CTRun,_ range:CFRange,_ dest:UnsafeMutablePointer<CGPoint>) {
    for (out,i) in r.span(range).enumerated() { dest[out] = CGPoint(x:r.glyphs[i].x,y:r.glyphs[i].y) }
}
public func CTRunGetGlyphs(_ r:CTRun,_ range:CFRange,_ dest:UnsafeMutablePointer<CGGlyph>) {
    for (out,i) in r.span(range).enumerated() { dest[out] = CGGlyph(exactly:r.glyphs[i].id) ?? 0 }
}
public func CTRunGetStringIndices(_ r:CTRun,_ range:CFRange,_ dest:UnsafeMutablePointer<CFIndex>) {
    for (out,i) in r.span(range).enumerated() { dest[out] = r.indices[i] }
}
public func CTRunDraw(_ r:CTRun,_ ctx:CGContext,_ range:CFRange) {
    let selected = r.span(range)
    guard !selected.isEmpty else { return }
    let key = r.attributes[kCTForegroundColorFromContextAttributeName] as? NSNumber
    let attr = r.attributes[kCTForegroundColorAttributeName]
    if key?.boolValue != true {
        // A following context-colored run (e.g. a truncation token) inherits the previous ink.
        ctx.setFillColor((attr as? STForeground)?.cgColor ?? (attr as? CGColor) ?? CGColor(gray:0,alpha:1))
    }
    ctx.stGlyphs(color:nil) { asPath in
        st_text_paint(r.shape.handle,r.id,Int32(selected.lowerBound),Int32(selected.count),ctx.raw,asPath ? 1 : 0)
    }
}
public func CTLineDraw(_ l:CTLine,_ ctx:CGContext) {
    for r in l.runs { CTRunDraw(r,ctx,CFRangeMake(0,0)) }
}

/// Search grapheme boundaries, then reshape the complete candidate. In particular,
/// do not cut inside a surrogate pair, a combining sequence or a ZWJ emoji.
public func CTLineCreateTruncatedLine(_ line:CTLine,_ width:Double,_ type:CTLineTruncationType,_ token:CTLine?) -> CTLine? {
    guard width >= 0 else { return nil }
    if line.shape.info.width <= width { return line }
    let source = line.shape.source
    guard source.length > 0 else { return line }
    let attrs = source.attributes(at:type == .start ? 0 : source.length-1,effectiveRange:nil)
    let marker = token?.shape.source ?? NSAttributedString(string:"…",attributes:attrs)
    var edges = [0]
    for ch in source.string { edges.append(edges.last! + ch.utf16.count) }
    func candidate(_ count:Int) -> CTLine {
        let left = type == .start ? 0 : type == .middle ? (count+1)/2 : count
        let a = edges[left], b = edges[edges.count-1-(count-left)]
        let result = NSMutableAttributedString(attributedString:source.attributedSubstring(from:NSRange(location:0,length:a)))
        result.append(marker)
        result.append(source.attributedSubstring(from:NSRange(location:b,length:source.length-b)))
        var indices = Array(line.positions.prefix(a))
        indices.append(contentsOf:(0..<marker.length).map { line.positions[min(a+$0,b)] })
        indices.append(contentsOf:line.positions.dropFirst(b))
        return CTLine(result,start:line.range.location,indices:indices,originalLength:line.range.length)
    }
    var best = candidate(0)
    guard best.shape.info.width <= width else { return nil }
    var low = 1, high = edges.count-2
    while low <= high {
        let n = (low+high)/2
        let attempt = candidate(n)
        if attempt.shape.info.width <= width {
            low = n+1
            best = attempt
        } else { high = n-1 }
    }
    return best
}
