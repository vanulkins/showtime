@_exported import Foundation
import STGraphics

public typealias CGGlyph = UInt16
public enum CGColorSpaceModel { case rgb, monochrome }
public final class CGColorSpace {
    public static let extendedSRGB="kCGColorSpaceExtendedSRGB"
    public static let displayP3 = "kCGColorSpaceDisplayP3"
    public static let sRGB = "kCGColorSpaceSRGB"
    public let model: CGColorSpaceModel
    public var supportsOutput: Bool { model == .rgb }
    public private(set) var name:String?
    public init?(name: String) {
        guard [Self.sRGB,Self.extendedSRGB].contains(name) else { return nil }
        self.name=name
        model = .rgb
    }
    fileprivate init(_ model: CGColorSpaceModel) { self.model = model; name=model == .rgb ? Self.sRGB:nil }
}
public func CGColorSpaceCreateDeviceRGB() -> CGColorSpace { CGColorSpace(.rgb) }
public func CGColorSpaceCreateDeviceGray() -> CGColorSpace { CGColorSpace(.monochrome) }

public struct CGColor: Equatable {
    public let rgba: [CGFloat]
    public var components: [CGFloat]? { rgba }
    public var alpha: CGFloat { rgba[3] }
    public init(red: CGFloat, green: CGFloat, blue: CGFloat, alpha: CGFloat) {
        rgba = [red,green,blue,alpha]
    }
    public init(gray: CGFloat, alpha: CGFloat) { self.init(red:gray,green:gray,blue:gray,alpha:alpha) }
    public func copy(alpha: CGFloat) -> CGColor? {
        CGColor(red:rgba[0],green:rgba[1],blue:rgba[2],alpha:alpha)
    }
}
public enum CGImageAlphaInfo: UInt32 {
    case none, premultipliedLast, premultipliedFirst, last, first, noneSkipLast, noneSkipFirst, alphaOnly
}
public struct CGBitmapInfo: OptionSet {
    public let rawValue: UInt32
    public init(rawValue: UInt32) { self.rawValue = rawValue }
    public static let byteOrder32Little = Self(rawValue: 2 << 12)
    public static let byteOrder32Big = Self(rawValue: 4 << 12)
    public static let alphaInfoMask = Self(rawValue: 31)
}
public enum CGBlendMode {
    case normal, copy, clear, multiply, screen, overlay, darken, lighten, colorDodge, colorBurn
    case softLight, hardLight, difference, exclusion, hue, saturation, color, luminosity
    case sourceIn, sourceOut, sourceAtop, destinationOver, destinationIn, destinationOut, destinationAtop, xor, plusLighter
    fileprivate var op: cairo_operator_t {
        switch self {
        case .normal: return CAIRO_OPERATOR_OVER
        case .copy: return CAIRO_OPERATOR_SOURCE
        case .clear: return CAIRO_OPERATOR_CLEAR
        case .multiply: return CAIRO_OPERATOR_MULTIPLY
        case .screen: return CAIRO_OPERATOR_SCREEN
        case .overlay: return CAIRO_OPERATOR_OVERLAY
        case .darken: return CAIRO_OPERATOR_DARKEN
        case .lighten: return CAIRO_OPERATOR_LIGHTEN
        case .colorDodge: return CAIRO_OPERATOR_COLOR_DODGE
        case .colorBurn: return CAIRO_OPERATOR_COLOR_BURN
        case .softLight: return CAIRO_OPERATOR_SOFT_LIGHT
        case .hardLight: return CAIRO_OPERATOR_HARD_LIGHT
        case .difference: return CAIRO_OPERATOR_DIFFERENCE
        case .exclusion: return CAIRO_OPERATOR_EXCLUSION
        case .hue: return CAIRO_OPERATOR_HSL_HUE
        case .saturation: return CAIRO_OPERATOR_HSL_SATURATION
        case .color: return CAIRO_OPERATOR_HSL_COLOR
        case .luminosity: return CAIRO_OPERATOR_HSL_LUMINOSITY
        case .sourceIn: return CAIRO_OPERATOR_IN
        case .sourceOut: return CAIRO_OPERATOR_OUT
        case .sourceAtop: return CAIRO_OPERATOR_ATOP
        case .destinationOver: return CAIRO_OPERATOR_DEST_OVER
        case .destinationIn: return CAIRO_OPERATOR_DEST_IN
        case .destinationOut: return CAIRO_OPERATOR_DEST_OUT
        case .destinationAtop: return CAIRO_OPERATOR_DEST_ATOP
        case .xor: return CAIRO_OPERATOR_XOR
        case .plusLighter: return CAIRO_OPERATOR_ADD
        }
    }
}
public enum CGLineCap { case butt, round, square }
public enum CGLineJoin { case miter, round, bevel }
public enum CGTextDrawingMode { case fill, stroke, fillStroke, invisible }
public enum CGPathFillRule { case winding, evenOdd }
public enum CGInterpolationQuality { case none, low, medium, high, `default` }
public struct CGGradientDrawingOptions: OptionSet {
    public let rawValue: UInt32
    public init(rawValue: UInt32) { self.rawValue = rawValue }
    public static let drawsBeforeStartLocation = Self(rawValue:1)
    public static let drawsAfterEndLocation = Self(rawValue:2)
}
public final class CGGradient {
    let stops: [(CGFloat,CGColor)]
    public init?(colorsSpace: CGColorSpace?, colors: NSArray, locations: UnsafePointer<CGFloat>?) {
        guard let colors = colors as? [CGColor], colors.count > 1 else { return nil }
        stops = colors.enumerated().map { index, color in
            (locations?[index] ?? CGFloat(index)/CGFloat(colors.count - 1), color)
        }
    }
}

public extension CGAffineTransform {
    var isIdentity: Bool { self == .identity }
    func concatenating(_ t: CGAffineTransform) -> CGAffineTransform {
        Self(a:t.a*a+t.c*b, b:t.b*a+t.d*b, c:t.a*c+t.c*d, d:t.b*c+t.d*d,
             tx:t.a*tx+t.c*ty+t.tx, ty:t.b*tx+t.d*ty+t.ty)
    }
    func translatedBy(x: CGFloat,y: CGFloat) -> Self { Self(translationX:x,y:y).concatenating(self) }
    func rotated(by angle: CGFloat) -> Self { Self(rotationAngle:angle).concatenating(self) }
    func scaledBy(x: CGFloat,y: CGFloat) -> Self { Self(scaleX:x,y:y).concatenating(self) }
}
public extension CGRect {
    func applying(_ t: CGAffineTransform) -> CGRect {
        let p = [CGPoint(x:minX,y:minY),CGPoint(x:maxX,y:minY),CGPoint(x:minX,y:maxY),CGPoint(x:maxX,y:maxY)].map { $0.applying(t) }
        return p.reduce(CGRect.null) { $0.union(CGRect(origin:$1,size:.zero)) }
    }
}
public extension CGSize {
    func applying(_ t: CGAffineTransform) -> CGSize {
        Self(width:width*t.a+height*t.c,height:width*t.b+height*t.d)
    }
}

public enum CGPathElementType:Int32 { case moveToPoint,addLineToPoint,addQuadCurveToPoint,addCurveToPoint,closeSubpath }
public struct CGPathElement {
    public let type:CGPathElementType
    public let points:UnsafeMutablePointer<CGPoint>
}
private struct PathElement:Equatable {
    let type:CGPathElementType
    var points:[CGPoint]
    init(_ kind:CGPathElementType,_ points:CGPoint...) { type=kind; self.points=points }
    func replay(_ ctx:CGContext) {
        switch type {
        case .moveToPoint:ctx.move(to:points[0])
        case .addLineToPoint:ctx.addLine(to:points[0])
        case .addCurveToPoint:ctx.addCurve(to:points[2],control1:points[0],control2:points[1])
        case .addQuadCurveToPoint:ctx.addQuadCurve(to:points[1],control:points[0])
        case .closeSubpath:ctx.closePath()
        }
    }
}

public class CGPath:Equatable {
    fileprivate var commands:[PathElement]=[]
    public init() {}
    public convenience init(roundedRect r:CGRect,cornerWidth:CGFloat,cornerHeight:CGFloat,transform:UnsafePointer<CGAffineTransform>?) {
        self.init()
        let x=max(0,min(cornerWidth,r.width/2)),y=max(0,min(cornerHeight,r.height/2))
        let p=CGMutablePath()
        if x==0 || y==0 { p.addRect(r) }
        else {
            let a=CGFloat.pi/2
            p.arc(CGPoint(x:r.maxX-x,y:r.minY+y),x,y,-a,0,false)
            p.arc(CGPoint(x:r.maxX-x,y:r.maxY-y),x,y,0,a,false)
            p.arc(CGPoint(x:r.minX+x,y:r.maxY-y),x,y,a,a*2,false)
            p.arc(CGPoint(x:r.minX+x,y:r.minY+y),x,y,a*2,a*3,false)
            p.closeSubpath()
        }
        commands=p.transformed(transform)
    }
    public convenience init(rect:CGRect,transform:UnsafePointer<CGAffineTransform>?) {
        self.init(roundedRect:rect,cornerWidth:0,cornerHeight:0,transform:transform)
    }
    public convenience init(ellipseIn r:CGRect,transform:UnsafePointer<CGAffineTransform>?) {
        self.init()
        let p=CGMutablePath()
        p.addEllipse(in:r)
        commands=p.transformed(transform)
    }
    public static func ==(a:CGPath,b:CGPath)->Bool { a === b || a.commands==b.commands }
    public var isEmpty:Bool { commands.isEmpty }
    public var currentPoint:CGPoint {
        if let p=commands.last?.points.last { return p }
        return commands.last(where: { $0.type == .moveToPoint })?.points.first ?? .zero
    }
    public var boundingBox:CGRect {
        commands.reduce(CGRect.null) { box,c in c.points.reduce(box) { $0.union(CGRect(origin:$1,size:.zero)) } }
    }
    public var boundingBoxOfPath:CGRect {
        guard let ctx=CGContext(stWidth:1,height:1) else { return .null }
        ctx.addPath(self)
        var x0=0.0,y0=0.0,x1=0.0,y1=0.0
        cairo_path_extents(ctx.raw,&x0,&y0,&x1,&y1)
        return CGRect(x:x0,y:y0,width:x1-x0,height:y1-y0)
    }
    fileprivate func transformed(_ matrix:UnsafePointer<CGAffineTransform>?) -> [PathElement] {
        guard let t=matrix?.pointee,t != .identity else { return commands }
        return commands.map { old in var value=old; value.points=old.points.map { $0.applying(t) }; return value }
    }
    public func copy() -> CGPath? { copy(using:nil) }
    public func copy(using transform:UnsafePointer<CGAffineTransform>?) -> CGPath? {
        let path=CGPath()
        path.commands=transformed(transform)
        return path
    }
    public func mutableCopy() -> CGMutablePath? {
        let path=CGMutablePath()
        path.commands=commands
        return path
    }
    public func applyWithBlock(_ body:(UnsafePointer<CGPathElement>)->Void) {
        for entry in commands {
            var points=entry.points.isEmpty ? [CGPoint.zero] : entry.points
            points.withUnsafeMutableBufferPointer { ptr in
                var element=CGPathElement(type:entry.type,points:ptr.baseAddress!)
                withUnsafePointer(to:&element,body)
            }
        }
    }
}
public final class CGMutablePath:CGPath {
    public func move(to p:CGPoint) { commands.append(PathElement(.moveToPoint,p)) }
    public func addLine(to p:CGPoint) { commands.append(PathElement(.addLineToPoint,p)) }
    public func addCurve(to p:CGPoint,control1 a:CGPoint,control2 b:CGPoint) { commands.append(PathElement(.addCurveToPoint,a,b,p)) }
    public func addQuadCurve(to p:CGPoint,control a:CGPoint) { commands.append(PathElement(.addQuadCurveToPoint,a,p)) }
    public func addRect(_ r:CGRect) {
        move(to:CGPoint(x:r.minX,y:r.minY))
        addLine(to:CGPoint(x:r.maxX,y:r.minY))
        addLine(to:CGPoint(x:r.maxX,y:r.maxY))
        addLine(to:CGPoint(x:r.minX,y:r.maxY))
        closeSubpath()
    }
    public func addEllipse(in r:CGRect) {
        guard !r.isEmpty else { return }
        move(to:CGPoint(x:r.maxX,y:r.midY))
        arc(CGPoint(x:r.midX,y:r.midY),r.width/2,r.height/2,0,.pi*2,false)
        closeSubpath()
    }
    public func addPath(_ p:CGPath,transform:CGAffineTransform = .identity) {
        var t=transform
        commands.append(contentsOf:p.transformed(&t))
    }
    fileprivate func arc(_ center:CGPoint,_ x:CGFloat,_ y:CGFloat,_ start:CGFloat,_ end:CGFloat,_ clockwise:Bool) {
        var delta=end-start
        guard delta.isFinite,x.isFinite,y.isFinite else { return }
        let turn=CGFloat.pi*2
        if abs(delta)>=turn { delta=clockwise ? -turn:turn }
        else if clockwise && delta>0 { delta-=turn }
        else if !clockwise && delta<0 { delta+=turn }
        let count=max(1,Int(ceil(abs(delta)*2 / .pi)))
        let step=delta/CGFloat(count)
        let k=4*tan(step/4)/3
        func point(_ a:CGFloat,_ tangent:CGFloat=0)->CGPoint {
            let cx=cos(a),sy=sin(a)
            return CGPoint(x:center.x+x*(cx-tangent*sy),y:center.y+y*(sy+tangent*cx))
        }
        let first=point(start)
        if commands.isEmpty { move(to:first) }
        else if first != currentPoint { addLine(to:first) }
        if delta==0 { return }
        for i in 0..<count {
            let a=start+CGFloat(i)*step
            addCurve(to:point(a+step),control1:point(a,k),control2:point(a+step,-k))
        }
    }
    public func addArc(center:CGPoint,radius:CGFloat,startAngle:CGFloat,endAngle:CGFloat,clockwise:Bool) {
        arc(center,radius,radius,startAngle,endAngle,clockwise)
    }
    public func closeSubpath() { commands.append(PathElement(.closeSubpath)) }
}

public final class CGImage {
    public let surface: OpaquePointer
    public var width: Int { Int(cairo_image_surface_get_width(surface)) }
    public var height: Int { Int(cairo_image_surface_get_height(surface)) }
    public var bytesPerRow: Int { Int(cairo_image_surface_get_stride(surface)) }
    public var bitsPerComponent: Int { 8 }
    public var bitsPerPixel: Int { 32 }
    public var bitmapInfo: CGBitmapInfo { CGBitmapInfo(rawValue: CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue) }
    public var colorSpace: CGColorSpace? { CGColorSpaceCreateDeviceRGB() }
    public convenience init?(png data: Data) {
        let handle = data.withUnsafeBytes { bytes in
            st_load_png(bytes.bindMemory(to:UInt8.self).baseAddress,bytes.count)
        }
        guard let handle else { return nil }
        self.init(taking:handle)
    }
    public init(taking surface: OpaquePointer) { self.surface = surface }
    deinit { cairo_surface_destroy(surface) }
    public func pngData() -> Data? {
        var bytes: UnsafeMutablePointer<UInt8>?
        var count: UInt = 0
        guard st_bitmap_png(surface,&bytes,&count) != 0, let bytes else { return nil }
        defer { st_bitmap_free(bytes) }
        return Data(bytes:bytes,count:Int(count))
    }
    public func cropping(to rect: CGRect) -> CGImage? {
        let r = rect.integral.intersection(CGRect(x:0,y:0,width:width,height:height))
        guard !r.isEmpty, let target = CGContext(stWidth:Int(r.width),height:Int(r.height)) else { return nil }
        cairo_set_source_surface(target.raw,surface,-r.minX,-r.minY)
        cairo_paint(target.raw)
        return CGImage(taking:cairo_surface_reference(target.surface)!)
    }
}

public final class CGContext {
    public let raw: OpaquePointer
    public let surface: OpaquePointer
    public let width, height: Int
    public var bitsPerComponent: Int { 8 }
    public var bitsPerPixel: Int { 32 }
    public var bytesPerRow: Int { Int(cairo_image_surface_get_stride(surface)) }
    public var colorSpace: CGColorSpace? { CGColorSpaceCreateDeviceRGB() }
    public var bitmapInfo: CGBitmapInfo { CGBitmapInfo(rawValue:CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue) }
    public var data: UnsafeMutableRawPointer? {
        cairo_surface_flush(surface)
        return cairo_image_surface_get_data(surface).map { UnsafeMutableRawPointer($0) }
    }
    public var textMatrix: CGAffineTransform = .identity
    public var textPosition = CGPoint.zero
    public var interpolationQuality: CGInterpolationQuality = .default
    public private(set) var hasDrawing = false
    private var cleanup: (() -> Void)?
    private var exportPixels: (() -> Void)?
    private struct Paint {
        var fill = CGColor(gray:0,alpha:1)
        var stroke = CGColor(gray:0,alpha:1)
        var alpha: CGFloat = 1
        var mode: CGTextDrawingMode = .fill
        var shadow: (CGSize,CGFloat,CGColor)?
        var smooth = true, subpixel = true, quantize = false
    }
    private var paint = Paint()
    private var stack: [Paint] = []
    private var masks: [(Int, OpaquePointer)] = []
    private func finishMasks() {
        while let (depth,mask) = masks.last, depth == stack.count {
            masks.removeLast()
            cairo_pop_group_to_source(raw)
            cairo_mask(raw,mask)
            cairo_pattern_destroy(mask)
        }
    }
    public func clip(to rect:CGRect,mask:CGImage) {
        guard !rect.isEmpty, let pattern = cairo_pattern_create_for_surface(mask.surface) else {
            clip(to:CGRect.zero)
            return
        }
        let sx = CGFloat(mask.width)/rect.width, sy = CGFloat(mask.height)/rect.height
        var transform = cairo_matrix_t(xx:sx,yx:0,xy:0,yy:-sy,x0:-rect.minX*sx,y0:rect.maxY*sy)
        cairo_pattern_set_matrix(pattern,&transform)
        cairo_pattern_set_extend(pattern,CAIRO_EXTEND_NONE)
        clip(to:rect)
        cairo_push_group(raw)
        masks.append((stack.count,pattern))
    }
    public init?(stWidth w:Int, height h:Int, bytes: UnsafeMutableRawPointer? = nil, stride:Int = 0) {
        guard w > 0, h > 0, w <= 16384, h <= 16384, w*h <= 16777216 else { return nil }
        let target: OpaquePointer?
        if let bytes {
            guard stride >= w*4, stride <= Int(Int32.max) else { return nil }
            target = cairo_image_surface_create_for_data(bytes.assumingMemoryBound(to:UInt8.self), CAIRO_FORMAT_ARGB32,Int32(w),Int32(h),Int32(stride))
        } else {
            target = st_bitmap_create(Int32(w),Int32(h))
        }
        guard let target, cairo_surface_status(target) == CAIRO_STATUS_SUCCESS else {
            if let target { cairo_surface_destroy(target) }
            return nil
        }
        width = w
        height = h
        surface = target
        raw = cairo_create(target)!
    }
    public convenience init?(data: UnsafeMutableRawPointer?,width:Int,height:Int,bitsPerComponent:Int,bytesPerRow:Int,
                              space:CGColorSpace,bitmapInfo:UInt32,
                              releaseCallback: ((UnsafeMutableRawPointer?,UnsafeMutableRawPointer?)->Void)? = nil,
                              releaseInfo: UnsafeMutableRawPointer? = nil) {
        guard bitsPerComponent == 8, let fmt = pixelLayout(space,bitmapInfo) else { return nil }
        self.init(stWidth:width,height:height,bytes:fmt == 0 ? data : nil,stride:bytesPerRow)
        if let data, fmt != 0 {
            guard bytesPerRow >= width * (fmt == 3 ? 1 : 4), bytesPerRow <= Int(Int32.max) else { return nil }
            let image = surface, pixels = data.assumingMemoryBound(to:UInt8.self)
            st_bitmap_import(image,pixels,Int32(bytesPerRow),fmt)
            exportPixels = { st_bitmap_export(image,pixels,Int32(bytesPerRow),fmt) }
        }
        cleanup = { releaseCallback?(releaseInfo,data) }
        translateBy(x:0,y:CGFloat(height))
        scaleBy(x:1,y:-1)
    }
    deinit { for (_,mask) in masks { cairo_pattern_destroy(mask) }; cairo_destroy(raw); cairo_surface_destroy(surface); cleanup?() }
    public func stMarkDirty() { cairo_surface_mark_dirty(surface); hasDrawing = true }
    public func makeImage() -> CGImage? {
        guard let duplicate = CGContext(stWidth:width,height:height) else { return nil }
        cairo_set_source_surface(duplicate.raw,surface,0,0)
        cairo_paint(duplicate.raw)
        return CGImage(taking:cairo_surface_reference(duplicate.surface)!)
    }
    public func saveGState() { stack.append(paint); cairo_save(raw) }
    public func restoreGState() {
        finishMasks()
        guard let prior = stack.popLast() else { return }
        paint = prior
        cairo_restore(raw)
    }
    public func translateBy(x: CGFloat,y: CGFloat) { cairo_translate(raw,x,y) }
    public func scaleBy(x: CGFloat,y: CGFloat) { cairo_scale(raw,x,y) }
    public func rotate(by radians: CGFloat) { cairo_rotate(raw,radians) }
    public func concatenate(_ t: CGAffineTransform) {
        var m = cairo_matrix_t(xx:t.a,yx:t.b,xy:t.c,yy:t.d,x0:t.tx,y0:t.ty)
        cairo_transform(raw,&m)
    }
    public var ctm: CGAffineTransform {
        var m = cairo_matrix_t()
        cairo_get_matrix(raw,&m)
        return CGAffineTransform(a:m.xx,b:m.yx,c:m.xy,d:m.yy,tx:m.x0,ty:m.y0)
    }
    public func setFillColor(_ color: CGColor) { paint.fill = color }
    public func setStrokeColor(_ color: CGColor) { paint.stroke = color }
    public func setAlpha(_ alpha: CGFloat) { paint.alpha = alpha }
    public func setTextDrawingMode(_ mode: CGTextDrawingMode) { paint.mode = mode }
    public func setBlendMode(_ mode: CGBlendMode) { cairo_set_operator(raw,mode.op) }
    public func setLineWidth(_ w:CGFloat) { cairo_set_line_width(raw,w) }
    public func setLineCap(_ cap:CGLineCap) { cairo_set_line_cap(raw,cap == .butt ? CAIRO_LINE_CAP_BUTT : cap == .square ? CAIRO_LINE_CAP_SQUARE : CAIRO_LINE_CAP_ROUND) }
    public func setLineJoin(_ join:CGLineJoin) { cairo_set_line_join(raw,join == .miter ? CAIRO_LINE_JOIN_MITER : join == .bevel ? CAIRO_LINE_JOIN_BEVEL : CAIRO_LINE_JOIN_ROUND) }
    public func setShadow(offset:CGSize,blur:CGFloat,color:CGColor?) {
        paint.shadow = color.map { (offset,blur,$0) }
    }
    private var groupAlpha=[CGFloat]()
    private var strokeAsPath=false
    public func beginTransparencyLayer(auxiliaryInfo:NSDictionary?) {
        groupAlpha.append(paint.alpha)
        cairo_push_group(raw)
        saveGState()
        paint.alpha=1
        paint.shadow=nil
        cairo_set_operator(raw,CAIRO_OPERATOR_OVER)
    }
    public func beginTransparencyLayer(in rect:CGRect,auxiliaryInfo:NSDictionary?) {
        beginTransparencyLayer(auxiliaryInfo:auxiliaryInfo)
        clip(to:rect)
    }
    public func endTransparencyLayer() {
        guard let opacity=groupAlpha.popLast() else { return }
        restoreGState()
        cairo_pop_group_to_source(raw)
        cairo_paint_with_alpha(raw,opacity)
        exportPixels?()
    }
    // Preserve the stroke coverage for a subsequent clip or fill. Cairo
    // provides the exact antialiasing, dash pattern, joins and end caps.
    public func replacePathWithStrokedPath() { strokeAsPath=true }
    public func beginPath() { strokeAsPath=false; cairo_new_path(raw) }
    public func closePath() { cairo_close_path(raw) }
    public func move(to p:CGPoint) { cairo_move_to(raw,p.x,p.y) }
    public func addLine(to p:CGPoint) { cairo_line_to(raw,p.x,p.y) }
    public func addRect(_ r:CGRect) { cairo_rectangle(raw,r.minX,r.minY,r.width,r.height) }
    public func addCurve(to p:CGPoint,control1 a:CGPoint,control2 b:CGPoint) {
        cairo_curve_to(raw,a.x,a.y,b.x,b.y,p.x,p.y)
    }
    public func addQuadCurve(to p:CGPoint,control a:CGPoint) {
        var x = 0.0, y = 0.0
        cairo_get_current_point(raw,&x,&y)
        let first = CGPoint(x:(x+2*a.x)/3,y:(y+2*a.y)/3)
        let second = CGPoint(x:(p.x+2*a.x)/3,y:(p.y+2*a.y)/3)
        addCurve(to:p,control1:first,control2:second)
    }
    public func addArc(center p:CGPoint,radius:CGFloat,startAngle a:CGFloat,endAngle b:CGFloat,clockwise:Bool) {
        if clockwise { cairo_arc_negative(raw,p.x,p.y,radius,a,b) }
        else { cairo_arc(raw,p.x,p.y,radius,a,b) }
    }
    public func addEllipse(in r:CGRect) {
        guard !r.isEmpty else { return }
        cairo_save(raw)
        cairo_new_sub_path(raw)
        translateBy(x:r.midX,y:r.midY)
        scaleBy(x:r.width/2,y:r.height/2)
        cairo_arc(raw,0,0,1,0,2 * .pi)
        cairo_close_path(raw)
        cairo_restore(raw)
    }
    fileprivate func rounded(_ r:CGRect,x:CGFloat,y:CGFloat) {
        let a = min(x,r.width/2), b = min(y,r.height/2)
        if a <= 0 || b <= 0 { addRect(r); return }
        cairo_save(raw)
        cairo_new_sub_path(raw)
        scaleBy(x:a,y:b)
        let half = Double.pi/2
        cairo_arc(raw,r.maxX/a-1,r.minY/b+1,1,-half,0)
        cairo_arc(raw,r.maxX/a-1,r.maxY/b-1,1,0,half)
        cairo_arc(raw,r.minX/a+1,r.maxY/b-1,1,half,2*half)
        cairo_arc(raw,r.minX/a+1,r.minY/b+1,1,2*half,3*half)
        cairo_close_path(raw)
        cairo_restore(raw)
    }
    public func addPath(_ path:CGPath) { for command in path.commands { command.replay(self) } }
    public func clip(using rule:CGPathFillRule = .winding) {
        if strokeAsPath {
            strokeAsPath=false
            cairo_push_group_with_content(raw,CAIRO_CONTENT_ALPHA)
            cairo_set_source_rgba(raw,1,1,1,1)
            cairo_stroke(raw)
            if let pattern=cairo_pop_group(raw) {
                cairo_push_group(raw)
                masks.append((stack.count,pattern))
            }
            return
        }
        cairo_set_fill_rule(raw,rule == .evenOdd ? CAIRO_FILL_RULE_EVEN_ODD : CAIRO_FILL_RULE_WINDING)
        cairo_clip(raw)
    }
    public func clip(to r:CGRect) { beginPath(); addRect(r); clip() }
    public func clip(to rects:[CGRect]) { beginPath(); for r in rects { addRect(r) }; clip() }
    public func resetClip() { finishMasks(); cairo_reset_clip(raw) }
    private func source(_ c: CGColor) {
        hasDrawing = true
        cairo_set_source_rgba(raw,c.rgba[0],c.rgba[1],c.rgba[2],c.alpha*paint.alpha)
    }
    public func fillPath(using rule: CGPathFillRule = .winding) {
        source(paint.fill)
        if strokeAsPath { strokeAsPath=false; cairo_stroke(raw); exportPixels?(); return }
        cairo_set_fill_rule(raw,rule == .evenOdd ? CAIRO_FILL_RULE_EVEN_ODD : CAIRO_FILL_RULE_WINDING)
        cairo_fill(raw)
        exportPixels?()
    }
    public func strokePath() { source(paint.stroke); cairo_stroke(raw); exportPixels?() }
    public func fill(_ r:CGRect) { beginPath(); addRect(r); fillPath() }
    public func stroke(_ r:CGRect) { beginPath(); addRect(r); strokePath() }
    public func fillEllipse(in r:CGRect) { beginPath(); addEllipse(in:r); fillPath() }
    public func strokeEllipse(in r:CGRect) { beginPath(); addEllipse(in:r); strokePath() }
    public func clear(_ r:CGRect) {
        saveGState()
        setBlendMode(.clear)
        fill(r)
        restoreGState()
    }
    public func draw(_ image:CGImage,in r:CGRect) {
        guard !r.isEmpty else { return }
        hasDrawing = true
        saveGState()
        clip(to:r)
        translateBy(x:r.minX,y:r.maxY)
        scaleBy(x:r.width/CGFloat(image.width),y:-r.height/CGFloat(image.height))
        cairo_set_source_surface(raw,image.surface,0,0)
        let pattern = cairo_get_source(raw)
        cairo_pattern_set_extend(pattern,CAIRO_EXTEND_PAD)
        cairo_pattern_set_filter(pattern,interpolationQuality == .none ? CAIRO_FILTER_NEAREST : CAIRO_FILTER_BEST)
        cairo_paint_with_alpha(raw,paint.alpha)
        exportPixels?()
        restoreGState()
    }
    public func drawLinearGradient(_ gradient:CGGradient,start:CGPoint,end:CGPoint,options:CGGradientDrawingOptions) {
        guard let p = cairo_pattern_create_linear(start.x,start.y,end.x,end.y) else { return }
        defer { cairo_pattern_destroy(p) }
        for (t,c) in gradient.stops { cairo_pattern_add_color_stop_rgba(p,t,c.rgba[0],c.rgba[1],c.rgba[2],c.alpha) }
        if !options.isEmpty { cairo_pattern_set_extend(p,CAIRO_EXTEND_PAD) }
        hasDrawing = true
        cairo_set_source(raw,p)
        cairo_paint_with_alpha(raw,paint.alpha)
        exportPixels?()
    }
    public func setAllowsAntialiasing(_ value:Bool) { cairo_set_antialias(raw,value ? CAIRO_ANTIALIAS_DEFAULT : CAIRO_ANTIALIAS_NONE) }
    public func setAllowsFontSmoothing(_ value:Bool) { paint.smooth = value }
    public func setShouldSmoothFonts(_ value:Bool) { paint.smooth = value }
    public func setAllowsFontSubpixelPositioning(_ value:Bool) { paint.subpixel = value }
    public func setShouldSubpixelPositionFonts(_ value:Bool) { paint.subpixel = value }
    public func setAllowsFontSubpixelQuantization(_ value:Bool) { paint.quantize = value }
    public func setShouldSubpixelQuantizeFonts(_ value:Bool) { paint.quantize = value }
    public func stGlyphs(color:CGColor?,paintRun:(Bool)->Void) {
        guard paint.mode != .invisible else { return }
        saveGState()
        defer { restoreGState() }
        translateBy(x:textPosition.x,y:textPosition.y)
        concatenate(textMatrix)
        scaleBy(x:1,y:-1)
        if let opts = cairo_font_options_create() {
            cairo_font_options_set_antialias(opts,paint.smooth ? CAIRO_ANTIALIAS_DEFAULT : CAIRO_ANTIALIAS_GRAY)
            cairo_font_options_set_hint_style(opts,paint.quantize ? CAIRO_HINT_STYLE_SLIGHT : CAIRO_HINT_STYLE_NONE)
            cairo_font_options_set_hint_metrics(opts,paint.subpixel ? CAIRO_HINT_METRICS_OFF : CAIRO_HINT_METRICS_ON)
            cairo_set_font_options(raw,opts)
            cairo_font_options_destroy(opts)
        }
        if let (offset,_,tint) = paint.shadow {
            cairo_save(raw)
            translateBy(x:offset.width,y:offset.height)
            source(tint)
            paintRun(false)
            cairo_restore(raw)
        }
        if paint.mode != .stroke {
            source(color ?? paint.fill)
            paintRun(false)
        }
        if paint.mode != .fill {
            beginPath()
            paintRun(true)
            strokePath()
        }
    }
}

public extension CGRect { func equalTo(_ other:CGRect) -> Bool { self == other } }
public extension CGPoint { func equalTo(_ other:CGPoint) -> Bool { self == other } }
public extension CGSize { func equalTo(_ other:CGSize) -> Bool { self == other } }

public extension CGContext {
    func addArc(tangent1End p:CGPoint,tangent2End q:CGPoint,radius:CGFloat) {
        var x = 0.0, y = 0.0
        cairo_get_current_point(raw,&x,&y)
        guard let (center,start,end,clockwise)=stTangent(x,y,p,q,radius) else { addLine(to:p); return }
        addArc(center:center,radius:radius,startAngle:start,endAngle:end,clockwise:clockwise)
    }
}

public enum CGColorRenderingIntent { case defaultIntent, absoluteColorimetric, relativeColorimetric, perceptual, saturation }
public final class CGDataProvider {
    let bytes: UnsafeRawPointer
    let size: Int
    private let release: () -> Void
    public init?(dataInfo:UnsafeMutableRawPointer?,data:UnsafeRawPointer,size:Int,
                 releaseData:@escaping (UnsafeMutableRawPointer?,UnsafeRawPointer,Int)->Void) {
        guard size > 0 else { return nil }
        self.size = size
        bytes = data
        release = { releaseData(dataInfo,data,size) }
    }
    deinit { release() }
}
private func pixelLayout(_ space:CGColorSpace,_ flags:UInt32) -> Int32? {
    if space.model == .monochrome { return 3 }
    let alpha = flags & CGBitmapInfo.alphaInfoMask.rawValue
    if alpha == CGImageAlphaInfo.premultipliedFirst.rawValue || alpha == CGImageAlphaInfo.noneSkipFirst.rawValue {
        return flags & 0x7000 == CGBitmapInfo.byteOrder32Little.rawValue ? 0 : 1
    }
    if alpha == CGImageAlphaInfo.premultipliedLast.rawValue { return 2 }
    return nil
}
public extension CGImage {
    convenience init?(width:Int,height:Int,bitsPerComponent:Int,bitsPerPixel:Int,
                      bytesPerRow:Int,space:CGColorSpace,bitmapInfo:CGBitmapInfo,provider:CGDataProvider,
                      decode:UnsafePointer<CGFloat>?,shouldInterpolate:Bool,intent:CGColorRenderingIntent) {
        guard let fmt = pixelLayout(space,bitmapInfo.rawValue), bitsPerComponent == 8,
              bitsPerPixel == (fmt == 3 ? 8 : 32), width > 0, height > 0,
              width <= 16384, height <= 16384, bytesPerRow <= Int(Int32.max),
              bytesPerRow >= width * (bitsPerPixel/8), bytesPerRow * height <= provider.size,
              decode == nil, let s = st_bitmap_create(Int32(width),Int32(height)) else { return nil }
        st_bitmap_import(s,provider.bytes.assumingMemoryBound(to:UInt8.self),Int32(bytesPerRow),fmt)
        self.init(taking:s)
    }
}

public extension CGContext {
    func setMiterLimit(_ limit:CGFloat) { cairo_set_miter_limit(raw,limit) }
    func setLineDash(phase:CGFloat,lengths:[CGFloat]) {
        guard lengths.isEmpty || (lengths.allSatisfy { $0 >= 0 } && lengths.contains { $0 > 0 }) else { return }
        cairo_set_dash(raw,lengths.map { Double($0) },Int32(lengths.count),phase)
    }
    func drawRadialGradient(_ gradient:CGGradient,startCenter a:CGPoint,startRadius r:CGFloat,
                            endCenter b:CGPoint,endRadius s:CGFloat,options:CGGradientDrawingOptions) {
        guard let p=cairo_pattern_create_radial(a.x,a.y,r,b.x,b.y,s) else { return }
        defer { cairo_pattern_destroy(p) }
        for (t,c) in gradient.stops { cairo_pattern_add_color_stop_rgba(p,t,c.rgba[0],c.rgba[1],c.rgba[2],c.alpha) }
        if !options.isEmpty { cairo_pattern_set_extend(p,CAIRO_EXTEND_PAD) }
        hasDrawing=true
        cairo_set_source(raw,p); cairo_paint_with_alpha(raw,paint.alpha)
        exportPixels?()
    }
    // Flatten in device tolerance, then compute arc lengths in the drawing coordinate system.
    func stSegments() -> [(CGPoint,CGPoint,CGFloat)] {
        guard let p=cairo_copy_path_flat(raw) else { return [] }
        defer { cairo_path_destroy(p) }
        guard let data=p.pointee.data else { return [] }
        var segments=[(CGPoint,CGPoint,CGFloat)]()
        var i=0, prev=CGPoint.zero, start=CGPoint.zero
        while i<Int(p.pointee.num_data) {
            let item=data[i].header
            guard item.length>0 else { break }
            var next=start
            if item.length>1 {
                let point=data[i+1].point
                next=CGPoint(x:point.x,y:point.y)
            }
            if item.type == CAIRO_PATH_MOVE_TO { start=next }
            else {
                let length=hypot(next.x-prev.x,next.y-prev.y)
                if length>0 { segments.append((prev,next,length)) }
            }
            prev=next
            i+=Int(item.length)
        }
        return segments
    }
    func stTrimPath(from:CGFloat,to:CGFloat) {
        let segments=stSegments()
        let total=segments.reduce(CGFloat.zero) { $0+$1.2 }
        beginPath()
        var d:CGFloat=0, last:CGPoint?
        for (a,b,length) in segments {
            let lo=max(0,(from*total-d)/length), hi=min(1,(to*total-d)/length)
            d += length
            if lo>=hi { continue }
            let start=CGPoint(x:a.x+(b.x-a.x)*lo,y:a.y+(b.y-a.y)*lo)
            let end=CGPoint(x:a.x+(b.x-a.x)*hi,y:a.y+(b.y-a.y)*hi)
            if start != last { move(to:start) }
            addLine(to:end)
            last=end
        }
    }
}

extension CGFloat: @retroactive _ObjectiveCBridgeable {
    public typealias _ObjectiveCType=NSNumber
    public func _bridgeToObjectiveC() -> NSNumber { NSNumber(value:Double(self)) }
    public static func _forceBridgeFromObjectiveC(_ source:NSNumber,result:inout CGFloat?) {
        result=CGFloat(source.doubleValue)
    }
    public static func _conditionallyBridgeFromObjectiveC(_ source:NSNumber,result:inout CGFloat?) -> Bool {
        result=CGFloat(source.doubleValue); return true
    }
    public static func _unconditionallyBridgeFromObjectiveC(_ source:NSNumber?) -> CGFloat { CGFloat(source?.doubleValue ?? 0) }
}

public extension CGColor {
    static let typeID:UInt=0x535401
    func converted(to space:CGColorSpace,intent:CGColorRenderingIntent,options:NSDictionary?) -> CGColor? {
        if space.model == .monochrome {
            return CGColor(gray:rgba[0]*0.2126+rgba[1]*0.7152+rgba[2]*0.0722,alpha:alpha)
        }
        return self
    }
}
public extension CGPath { static let typeID:UInt=0x535402 }
public extension CGImage { static let typeID:UInt=0x535403 }
public func STGraphicsTypeID(_ value:Any)->UInt {
    switch value {
    case is CGColor:return CGColor.typeID
    case is CGPath:return CGPath.typeID
    case is CGImage:return CGImage.typeID
    default:return 0
    }
}
public func CGAffineTransformMakeScale(_ x:CGFloat,_ y:CGFloat)->CGAffineTransform { CGAffineTransform(scaleX:x,y:y) }
public func CGAffineTransformMakeTranslation(_ x:CGFloat,_ y:CGFloat)->CGAffineTransform { CGAffineTransform(translationX:x,y:y) }
public func CGAffineTransformMakeRotation(_ a:CGFloat)->CGAffineTransform { CGAffineTransform(rotationAngle:a) }


private func stTangent(_ x:CGFloat,_ y:CGFloat,_ p:CGPoint,_ q:CGPoint,_ radius:CGFloat) -> (CGPoint,CGFloat,CGFloat,Bool)? {
        let a = CGPoint(x:x-p.x,y:y-p.y), b = CGPoint(x:q.x-p.x,y:q.y-p.y)
        let m = hypot(a.x,a.y), n = hypot(b.x,b.y)
        let cross = a.x*b.y-a.y*b.x
        guard radius > 0, m > 0, n > 0, abs(cross) > m*n*1e-10 else { return nil }
        let angle = acos(max(-1,min(1,(a.x*b.x+a.y*b.y)/(m*n))))
        let d = radius / tan(angle/2)
        let start = CGPoint(x:p.x+a.x*d/m,y:p.y+a.y*d/m)
        let end = CGPoint(x:p.x+b.x*d/n,y:p.y+b.y*d/n)
        let r = cross > 0 ? radius : -radius
        let center = CGPoint(x:start.x-a.y*r/m,y:start.y+a.x*r/m)
        return (center,atan2(start.y-center.y,start.x-center.x),atan2(end.y-center.y,end.x-center.x),cross>0)
}

public extension CGMutablePath {
    func addArc(tangent1End p:CGPoint,tangent2End q:CGPoint,radius:CGFloat) {
        let x=currentPoint.x,y=currentPoint.y
        guard let (center,start,end,clockwise)=stTangent(x,y,p,q,radius) else { addLine(to:p); return }
        addArc(center:center,radius:radius,startAngle:start,endAngle:end,clockwise:clockwise)
    }
}
