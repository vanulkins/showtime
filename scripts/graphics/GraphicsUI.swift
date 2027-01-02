import Foundation
import CoreGraphics
import CoreText

extension UIColor: STForeground {
    public func setFill() { UIGraphicsGetCurrentContext()?.setFillColor(cgColor) }
    public func setStroke() { UIGraphicsGetCurrentContext()?.setStrokeColor(cgColor) }
    public func set() { setFill(); setStroke() }
}

public struct UIEdgeInsets: Equatable {
    public var top, left, bottom, right: CGFloat
    public static let zero = Self()
    public init(top:CGFloat = 0,left:CGFloat = 0,bottom:CGFloat = 0,right:CGFloat = 0) {
        self.top = top; self.left = left; self.bottom = bottom; self.right = right
    }
}
public extension CGRect {
    func inset(by e:UIEdgeInsets) -> CGRect {
        CGRect(x:minX+e.left,y:minY+e.top,width:width-e.left-e.right,height:height-e.top-e.bottom)
    }
}
public struct UIAccessibilityTraits: OptionSet {
    public let rawValue: UInt64
    public init(rawValue:UInt64) { self.rawValue = rawValue }
    public static let button = Self(rawValue:1)
    public static let link = Self(rawValue:2)
    public static let image = Self(rawValue:4)
    public static let selected = Self(rawValue:8)
    public static let staticText = Self(rawValue:64)
    public static let notEnabled = Self(rawValue:256)
    public static let adjustable = Self(rawValue:4096)
    public static let header = Self(rawValue:65536)
    public static let toggleButton = Self(rawValue:1<<53)
}
open class UIAccessibilityElement: NSObject {
    public weak var accessibilityContainer: AnyObject?
    public init(accessibilityContainer:Any) { self.accessibilityContainer = accessibilityContainer as AnyObject }
    open func accessibilityActivate() -> Bool { false }
    public var accessibilityFrame = CGRect.zero
    public var accessibilityTraits: UIAccessibilityTraits = []
    public var accessibilityLabel: String?
    public var accessibilityValue:String?
    public var accessibilityHint:String?
    public var accessibilityIdentifier:String?
}
public struct NSUnderlineStyle: OptionSet {
    public let rawValue:Int
    public init(rawValue:Int) { self.rawValue = rawValue }
    public static let single = Self(rawValue:1)
    public static let patternDot = Self(rawValue:0x100)
    public static let thick = Self(rawValue:2)
    public static let double = Self(rawValue:9)
}
public extension NSAttributedString.Key {
    static let backgroundColor = Self("NSBackgroundColor")
    static let underlineStyle = Self("NSUnderline")
    static let underlineColor = Self("NSUnderlineColor")
    static let strikethroughStyle = Self("NSStrikethrough")
    static let strikethroughColor = Self("NSStrikethroughColor")
    static let kern = Self("NSKern")
    static let baselineOffset = Self("NSBaselineOffset")
    static let attachment = Self("NSAttachment")
    static let link = Self("NSLink")
    static let strokeColor = Self("NSStrokeColor")
    static let strokeWidth = Self("NSStrokeWidth")
}
public extension NSAttributedString {
    convenience init(stEmpty:Void = ()) { self.init(string:"") }
    func size() -> CGSize {
        let line = CTLineCreateWithAttributedString(self)
        var a: CGFloat = 0, d: CGFloat = 0
        let w = CTLineGetTypographicBounds(line,&a,&d,nil)
        return CGSize(width:w,height:a+d)
    }
    func draw(at point: CGPoint) {
        guard let ctx = UIGraphicsGetCurrentContext() else { return }
        let line = CTLineCreateWithAttributedString(self)
        var a: CGFloat = 0
        CTLineGetTypographicBounds(line,&a,nil,nil)
        let matrix = ctx.textMatrix, position = ctx.textPosition
        ctx.textMatrix = CGAffineTransform(scaleX:1,y:-1)
        ctx.textPosition = CGPoint(x:point.x,y:point.y+a)
        CTLineDraw(line,ctx)
        ctx.textMatrix = matrix
        ctx.textPosition = position
    }
}

private final class ImageStack {
    var values: [(CGContext,CGFloat)] = []
    static var current: ImageStack {
        let thread = Thread.current.threadDictionary
        let key = "ST.Graphics.ImageStack"
        if let result = thread[key] as? ImageStack { return result }
        let result = ImageStack()
        thread[key] = result
        return result
    }
}
public func UIGraphicsGetCurrentContext() -> CGContext? { ImageStack.current.values.last?.0 }
public func UIGraphicsPushContext(_ context:CGContext) { ImageStack.current.values.append((context,1)) }
public func UIGraphicsPopContext() { _ = ImageStack.current.values.popLast() }
public func UIGraphicsBeginImageContextWithOptions(_ size:CGSize,_ opaque:Bool,_ scale:CGFloat) {
    let factor = scale > 0 ? scale : UIScreen.main.scale
    let w = Int(ceil(size.width*factor)), h = Int(ceil(size.height*factor))
    guard let ctx = CGContext(stWidth:w,height:h) else { preconditionFailure("Invalid image extent") }
    ctx.scaleBy(x:factor,y:factor)
    if opaque { ctx.fill(CGRect(origin:.zero,size:size)) }
    ImageStack.current.values.append((ctx,factor))
}
public func UIGraphicsBeginImageContext(_ size:CGSize) { UIGraphicsBeginImageContextWithOptions(size,false,1) }
public func UIGraphicsGetImageFromCurrentImageContext() -> UIImage? {
    guard let (ctx,scale) = ImageStack.current.values.last, let img = ctx.makeImage() else { return nil }
    return UIImage(cgImage:img,scale:scale,orientation:.up)
}
public func UIGraphicsEndImageContext() { UIGraphicsPopContext() }
public func UIRectFill(_ rect:CGRect) { UIGraphicsGetCurrentContext()?.fill(rect) }

public final class UIImage {
    public enum ResizingMode { case tile, stretch }
    public private(set) var resizingMode: ResizingMode = .stretch
    public private(set) var capInsets: UIEdgeInsets = .zero
    public enum RenderingMode { case automatic, alwaysOriginal, alwaysTemplate }
    public enum Orientation: Int { case up, down, left, right, upMirrored, downMirrored, leftMirrored, rightMirrored }
    public let name: String
    public let scale: CGFloat
    public let imageOrientation: Orientation
    public let cgImage: CGImage?
    public var size: CGSize {
        guard let img = cgImage else { return .zero }
        return CGSize(width:CGFloat(img.width)/scale,height:CGFloat(img.height)/scale)
    }
    public private(set) var renderingMode: RenderingMode = .automatic
    public init() {
        self.cgImage = nil
        self.scale = 1
        imageOrientation = .up
        name = ""
    }
    public init(cgImage:CGImage,scale:CGFloat = 1,orientation:Orientation = .up) {
        self.cgImage = cgImage
        self.scale = scale
        imageOrientation = orientation
        name = ""
    }
    public convenience init?(data: Data, scale:CGFloat = 1) {
        guard let image = CGImage(png:data) else { return nil }
        self.init(cgImage:image,scale:scale)
    }
    private static let assets: [String:[String:Any]] = {
        guard let data = try? Data(contentsOf:URL(fileURLWithPath:"graphics-assets.json")) else { return [:] }
        return (try? JSONSerialization.jsonObject(with:data)) as? [String:[String:Any]] ?? [:]
    }()
    public init?(named name:String) {
        guard let asset = Self.assets[name], let file = asset["path"] as? String,
              let data = try? Data(contentsOf:URL(fileURLWithPath:file)), let image = CGImage(png:data) else { return nil }
        cgImage = image
        self.name = name
        scale = (asset["scale"] as? NSNumber)?.doubleValue ?? 1
        imageOrientation = .up
    }
    public convenience init?(named name:String,in bundle:Bundle?,compatibleWith:Any?) { self.init(named:name) }
    public func pngData() -> Data? { cgImage?.pngData() }
    public func resizableImage(withCapInsets insets:UIEdgeInsets,resizingMode mode:ResizingMode = .stretch) -> UIImage {
        let copy = withRenderingMode(renderingMode)
        copy.capInsets = insets
        copy.resizingMode = mode
        return copy
    }
    public func stretchableImage(withLeftCapWidth left:Int,topCapHeight top:Int) -> UIImage {
        resizableImage(withCapInsets:UIEdgeInsets(top:CGFloat(top),left:CGFloat(left),
                         bottom:max(0,size.height-CGFloat(top)-1),right:max(0,size.width-CGFloat(left)-1)))
    }
    public func withRenderingMode(_ mode:RenderingMode) -> UIImage {
        guard let image = cgImage else { return self }
        let value = UIImage(cgImage:image,scale:scale,orientation:imageOrientation)
        value.renderingMode = mode
        return value
    }
    public func draw(in rect:CGRect,blendMode:CGBlendMode = .normal,alpha:CGFloat = 1) {
        guard let img = cgImage, let ctx = UIGraphicsGetCurrentContext() else { return }
        ctx.saveGState()
        ctx.setBlendMode(blendMode)
        ctx.setAlpha(alpha)
        if capInsets == .zero || rect.size == size {
            drawPatch(img,in:rect,context:ctx)
        } else {
            // Fixed caps keep their physical point size. Only the center bands stretch.
            func stops(_ total:CGFloat,_ a:CGFloat,_ b:CGFloat) -> [CGFloat] {
                let k = a+b > total ? total/(a+b) : 1
                return [0,(a*k*scale).rounded()/scale,total-(b*k*scale).rounded()/scale,total]
            }
            let sx = stops(size.width,capInsets.left,capInsets.right)
            let sy = stops(size.height,capInsets.top,capInsets.bottom)
            let dx = stops(rect.width,capInsets.left,capInsets.right)
            let dy = stops(rect.height,capInsets.top,capInsets.bottom)
            for y in 0..<3 {
                for x in 0..<3 {
                    let source = CGRect(x:(sx[x]*scale).rounded(),y:(sy[y]*scale).rounded(),
                        width:((sx[x+1]-sx[x])*scale).rounded(),height:((sy[y+1]-sy[y])*scale).rounded())
                    let target = CGRect(x:rect.minX+dx[x],y:rect.minY+dy[y],
                        width:dx[x+1]-dx[x],height:dy[y+1]-dy[y])
                    guard !target.isEmpty, let patch = img.cropping(to:source) else { continue }
                    if resizingMode == .stretch || (x != 1 && y != 1) {
                        drawPatch(patch,in:target,context:ctx)
                    } else {
                        ctx.saveGState()
                        ctx.clip(to:target)
                        let step = CGSize(width:source.width/scale,height:source.height/scale)
                        var py = target.minY
                        while py < target.maxY {
                            var px = target.minX
                            while px < target.maxX {
                                drawPatch(patch,in:CGRect(origin:CGPoint(x:px,y:py),size:step),context:ctx)
                                px += step.width
                            }
                            py += step.height
                        }
                        ctx.restoreGState()
                    }
                }
            }
        }
        ctx.restoreGState()
    }
    private func drawPatch(_ patch:CGImage,in r:CGRect,context ctx:CGContext) {
        ctx.saveGState()
        ctx.translateBy(x:r.minX,y:r.maxY)
        ctx.scaleBy(x:1,y:-1)
        ctx.draw(patch,in:CGRect(origin:.zero,size:r.size))
        ctx.restoreGState()
    }
    public func draw(at point:CGPoint) { draw(in:CGRect(origin:point,size:size)) }
}
public final class UIBezierPath {
    private var path = CGMutablePath()
    public var cgPath: CGPath {
        get { path }
        set { path = newValue.mutableCopy() ?? CGMutablePath() }
    }
    public var lineWidth: CGFloat = 1
    public init() {}
    public init(roundedRect r:CGRect,cornerRadius c:CGFloat) {
        path.addPath(CGPath(roundedRect:r,cornerWidth:c,cornerHeight:c,transform:nil))
    }
    public init(rect:CGRect) { path.addRect(rect) }
    public init(ovalIn rect:CGRect) { path.addEllipse(in:rect) }
    public init(cgPath:CGPath) { path.addPath(cgPath) }
    public func move(to p:CGPoint) { path.move(to:p) }
    public func addLine(to p:CGPoint) { path.addLine(to:p) }
    public func addArc(withCenter p:CGPoint,radius:CGFloat,startAngle a:CGFloat,endAngle b:CGFloat,clockwise:Bool) {
        path.addArc(center:p,radius:radius,startAngle:a,endAngle:b,clockwise:!clockwise)
    }
    public func addCurve(to p:CGPoint,controlPoint1 a:CGPoint,controlPoint2 b:CGPoint) { path.addCurve(to:p,control1:a,control2:b) }
    public func close() { path.closeSubpath() }
    public func fill() { guard let ctx = UIGraphicsGetCurrentContext() else { return }; ctx.addPath(path); ctx.fillPath() }
    public func stroke() { guard let ctx = UIGraphicsGetCurrentContext() else { return }; ctx.addPath(path); ctx.setLineWidth(lineWidth); ctx.strokePath() }
    public func addClip() { guard let ctx = UIGraphicsGetCurrentContext() else { return }; ctx.addPath(path); ctx.clip() }
}

extension UIView {
    func stRasterized() -> Data? { stRasterized(layer.stPresentation()) }
    func stRasterized(_ layer:CALayer) -> Data? { stContent(layer)?.pngData() }
    private func stContentRect(_ imageSize:CGSize, in bounds:CGRect) -> CGRect {
        guard imageSize.width > 0, imageSize.height > 0 else { return bounds }
        switch contentMode {
        case .center:
            return CGRect(x:bounds.midX-imageSize.width/2,y:bounds.midY-imageSize.height/2,
                width:imageSize.width,height:imageSize.height)
        case .scaleAspectFit, .scaleAspectFill:
            let ratio: CGFloat
            if contentMode == .scaleAspectFill {
                ratio = max(bounds.width/imageSize.width,bounds.height/imageSize.height)
            } else {
                ratio = min(bounds.width/imageSize.width,bounds.height/imageSize.height)
            }
            let size = CGSize(width:imageSize.width*ratio,height:imageSize.height*ratio)
            return CGRect(x:bounds.midX-size.width/2,y:bounds.midY-size.height/2,
                width:size.width,height:size.height)
        default:
            return bounds
        }
    }
    func stContent(_ layer:CALayer) -> CGImage? {
        let bounds=layer.bounds, alpha=layer.opacity, isHidden=layer.isHidden
        let scale = UIScreen.main.scale
        guard !isHidden, alpha > 0, !bounds.isEmpty else { return nil }
        let w = (bounds.width*scale).rounded(.up), h = (bounds.height*scale).rounded(.up)
        guard w.isFinite && h.isFinite, max(w,h) <= 16384, w*h <= 12000000,
              let ctx = CGContext(stWidth:Int(w),height:Int(h)) else { return nil }
        ctx.scaleBy(x:scale,y:scale)
        ctx.translateBy(x:-bounds.minX,y:-bounds.minY)
        UIGraphicsPushContext(ctx)
        defer { UIGraphicsPopContext() }
        if let pixels = layer.contents as? CGImage {
            var picture = UIImage(cgImage:pixels,scale:layer.contentsScale)
            let c = layer.contentsCenter
            if c != CGRect(x:0,y:0,width:1,height:1) {
                let sz = picture.size
                let caps = UIEdgeInsets(top:c.minY*sz.height,left:c.minX*sz.width,
                    bottom:(1-c.maxY)*sz.height,right:(1-c.maxX)*sz.width)
                picture = picture.resizableImage(withCapInsets:caps)
            }
            picture.draw(in:stContentRect(picture.size,in:bounds))
            if let tint = layer.stLayerTintColor {
                ctx.saveGState()
                ctx.setBlendMode(.sourceIn)
                ctx.setFillColor(tint)
                ctx.fill(bounds)
                ctx.restoreGState()
            }
        }
        layer.draw(in:ctx)
        draw(bounds)
        stOwner?.stDraw(bounds)
        if let image = (self as? UIImageView)?.stDisplayImage, image.name.isEmpty {
            image.draw(in:stContentRect(image.size,in:bounds))
        }
        return ctx.hasDrawing ? ctx.makeImage() : nil
    }
}

public extension UIColor {
    @discardableResult func getRed(_ r:UnsafeMutablePointer<CGFloat>?,green g:UnsafeMutablePointer<CGFloat>?,
                 blue b:UnsafeMutablePointer<CGFloat>?,alpha a:UnsafeMutablePointer<CGFloat>?) -> Bool {
        r?.pointee = rgba[0]; g?.pointee = rgba[1]; b?.pointee = rgba[2]; a?.pointee = rgba[3]
        return true
    }
    @discardableResult func getWhite(_ w:UnsafeMutablePointer<CGFloat>?,alpha a:UnsafeMutablePointer<CGFloat>?) -> Bool {
        guard rgba[0] == rgba[1], rgba[1] == rgba[2] else { return false }
        w?.pointee = rgba[0]; a?.pointee = rgba[3]
        return true
    }
}

public extension String {
    // Foundation on Linux omits .byWords. Let its ICU engine segment Unicode word boundaries.
    func stEnumerateWords(in region:Range<String.Index>, using body:(String?,Range<String.Index>,Range<String.Index>,inout Bool)->Void) {
        let pattern = try! NSRegularExpression(pattern:"\\b.+?\\b",options:[.useUnicodeWordBoundaries,.dotMatchesLineSeparators])
        for match in pattern.matches(in:self,range:NSRange(region,in:self)) {
            guard let r = Range(match.range,in:self), self[r].contains(where:{ $0.isLetter || $0.isNumber }) else { continue }
            var stop = false
            body(String(self[r]),r,r,&stop)
            if stop { break }
        }
    }
}

public extension NSMutableDictionary {
    func setValue(_ value:Any?,forKey key:String) {
        if let value { self[key] = value } else { removeObject(forKey:key) }
    }
}

public enum UIDisplayGamut { case unspecified, SRGB, P3 }
public enum UIUserInterfaceStyle: Int { case unspecified, light, dark }
public enum UIUserInterfaceIdiom: Int { case unspecified = -1, phone, pad, tv, carPlay, mac, vision }
public enum UIUserInterfaceSizeClass: Int { case unspecified, compact, regular }
public final class UITraitCollection {
    public static var current = UITraitCollection()
    public func performAsCurrent(_ body:()->Void) {
        let previous=Self.current
        Self.current=self
        defer { Self.current=previous }
        body()
    }
    public var displayGamut: UIDisplayGamut = .SRGB
    public var displayScale: CGFloat { UIScreen.main.scale }
    public var userInterfaceStyle: UIUserInterfaceStyle
    private var stHorizontalSizeClass: UIUserInterfaceSizeClass?
    private var stVerticalSizeClass: UIUserInterfaceSizeClass?
    public var userInterfaceIdiom: UIUserInterfaceIdiom { UIScreen.main.bounds.width >= 768 ? .pad : .phone }
    public var horizontalSizeClass: UIUserInterfaceSizeClass {
        stHorizontalSizeClass ?? (UIScreen.main.bounds.width >= 600 ? .regular : .compact)
    }
    public var verticalSizeClass: UIUserInterfaceSizeClass {
        stVerticalSizeClass ?? (UIScreen.main.bounds.height >= 480 ? .regular : .compact)
    }
    public init(userInterfaceStyle: UIUserInterfaceStyle = .unspecified) {
        if userInterfaceStyle != .unspecified { self.userInterfaceStyle = userInterfaceStyle }
        else { self.userInterfaceStyle = ProcessInfo.processInfo.environment["ST_APPEARANCE"] == "dark" ? .dark : .light }
    }
    init(size: CGSize, userInterfaceStyle: UIUserInterfaceStyle) {
        self.userInterfaceStyle = userInterfaceStyle
        self.stHorizontalSizeClass = size.width >= 600 ? .regular : .compact
        self.stVerticalSizeClass = size.height >= 480 ? .regular : .compact
    }
    func stMatches(_ other: UITraitCollection) -> Bool {
        userInterfaceStyle == other.userInterfaceStyle
            && horizontalSizeClass == other.horizontalSizeClass
            && verticalSizeClass == other.verticalSizeClass
            && userInterfaceIdiom == other.userInterfaceIdiom
    }
}
public extension UIScreen { var traitCollection: UITraitCollection { .current } }


public final class UIGraphicsImageRendererFormat {
    public enum Range { case unspecified, automatic, standard, extended }
    public var preferredRange: Range = .standard
    public var scale = UIScreen.main.scale
    public var opaque = false
    public init() {}
    public static func preferred() -> UIGraphicsImageRendererFormat { Self.init() }
}
public final class UIGraphicsImageRendererContext {
    public let cgContext: CGContext
    fileprivate init(_ ctx:CGContext) { cgContext = ctx }
    public func fill(_ rect:CGRect) { cgContext.fill(rect) }
    public func stroke(_ rect:CGRect) { cgContext.stroke(rect) }
}
public final class UIGraphicsImageRenderer {
    public let bounds: CGRect
    public let format: UIGraphicsImageRendererFormat
    public init(bounds:CGRect,format:UIGraphicsImageRendererFormat = .init()) {
        self.bounds = bounds
        self.format = format
    }
    public convenience init(size:CGSize,format:UIGraphicsImageRendererFormat = .init()) {
        self.init(bounds:CGRect(origin:.zero,size:size),format:format)
    }
    public func image(actions:(UIGraphicsImageRendererContext)->Void) -> UIImage {
        precondition(format.preferredRange != .extended,"Extended range rendering is unavailable")
        UIGraphicsBeginImageContextWithOptions(bounds.size,format.opaque,format.scale)
        defer { UIGraphicsEndImageContext() }
        let ctx = UIGraphicsGetCurrentContext()!
        ctx.translateBy(x:-bounds.minX,y:-bounds.minY)
        actions(UIGraphicsImageRendererContext(ctx))
        return UIGraphicsGetImageFromCurrentImageContext()!
    }
    public func pngData(actions:(UIGraphicsImageRendererContext)->Void) -> Data {
        image(actions:actions).pngData()!
    }
}

public enum NSLineBreakMode:Int {
    case byWordWrapping,byCharWrapping,byClipping,byTruncatingHead,byTruncatingTail,byTruncatingMiddle
}
public enum UIAccessibilityScrollDirection:Int { case right=1,left,up,down,next,previous }
open class UIAccessibilityCustomAction:NSObject {
    public var name:String
    private let handler:(UIAccessibilityCustomAction)->Bool
    public init(name:String,actionHandler:@escaping (UIAccessibilityCustomAction)->Bool) {
        self.name=name; handler=actionHandler
    }
    public convenience init(name:String,target:Any?,selector:Selector) {
        let st=STTarget(target,selector)
        self.init(name:name) { action in st.action.send(to:st.target,sender:action) }
    }
    @discardableResult public func perform()->Bool { handler(self) }
}

public extension UIColor {
    convenience init(hue:CGFloat,saturation:CGFloat,brightness:CGFloat,alpha:CGFloat) {
        let h=(hue-floor(hue))*6
        let n=Int(floor(h)),f=h-CGFloat(n),v=brightness
        let p=v*(1-saturation),q=v*(1-saturation*f),t=v*(1-saturation*(1-f))
        let components:[(CGFloat,CGFloat,CGFloat)]=[(v,t,p),(q,v,p),(p,v,t),(p,q,v),(t,p,v),(v,p,q)]
        let (r,g,b)=components[n%6]
        self.init(red:r,green:g,blue:b,alpha:alpha)
    }
    @discardableResult func getHue(_ h:UnsafeMutablePointer<CGFloat>?,saturation s:UnsafeMutablePointer<CGFloat>?,
                 brightness v:UnsafeMutablePointer<CGFloat>?,alpha a:UnsafeMutablePointer<CGFloat>?)->Bool {
        let r=rgba[0],g=rgba[1],b=rgba[2]
        let top=max(r,g,b),delta=top-min(r,g,b)
        var hue:CGFloat=0
        if delta>0 {
            if top==r { hue=(g-b)/delta }
            else if top==g { hue=2+(b-r)/delta }
            else { hue=4+(r-g)/delta }
            if hue<0 { hue+=6 }
        }
        h?.pointee=hue/6
        s?.pointee=top>0 ? delta/top:0
        v?.pointee=top
        a?.pointee=rgba[3]
        return true
    }
}

public extension CALayer {
    private var stLocalMatrix:CGAffineTransform {
        let x=bounds.minX+bounds.width*anchorPoint.x,y=bounds.minY+bounds.height*anchorPoint.y
        return CGAffineTransform(translationX:-x,y:-y).concatenating(affineTransform())
            .concatenating(CGAffineTransform(translationX:position.x,y:position.y))
    }
    private var stGlobalMatrix:CGAffineTransform {
        guard let parent=superlayer else { return stLocalMatrix }
        let pivot=CGPoint(x:parent.bounds.minX+parent.bounds.width*parent.anchorPoint.x,
                          y:parent.bounds.minY+parent.bounds.height*parent.anchorPoint.y)
        let sub=CATransform3DGetAffineTransform(parent.sublayerTransform)
        return stLocalMatrix.concatenating(CGAffineTransform(translationX:-pivot.x,y:-pivot.y))
            .concatenating(sub).concatenating(CGAffineTransform(translationX:pivot.x,y:pivot.y))
            .concatenating(parent.stGlobalMatrix)
    }
    func convert(_ point:CGPoint,to other:CALayer?)->CGPoint {
        point.applying(stGlobalMatrix.concatenating(other?.stGlobalMatrix.inverted() ?? .identity))
    }
    func convert(_ point:CGPoint,from other:CALayer?)->CGPoint {
        point.applying((other?.stGlobalMatrix ?? .identity).concatenating(stGlobalMatrix.inverted()))
    }
    func convert(_ r:CGRect,to other:CALayer?)->CGRect {
        r.applying(stGlobalMatrix.concatenating(other?.stGlobalMatrix.inverted() ?? .identity))
    }
    func convert(_ r:CGRect,from other:CALayer?)->CGRect {
        r.applying((other?.stGlobalMatrix ?? .identity).concatenating(stGlobalMatrix.inverted()))
    }
    func stMaskNode(in bounds:CGRect) -> [String:Any] {
        if stView == nil, let png = stMaskRaster(in:bounds) {
            return ["type":String(describing:type(of:self)),
                    "frame":[bounds.minX,bounds.minY,bounds.width,bounds.height],
                    "alpha":CGFloat(opacity),"hidden":isHidden,"clip":false,"radius":CGFloat(0),
                    "border":CGFloat(0),"origin":[CGFloat(0),CGFloat(0)],"children":[],
                    "raster":png.base64EncodedString()]
        }
        return stNode()
    }
    private func stMaskRaster(in bounds:CGRect) -> Data? {
        guard let shape = self as? CAShapeLayer, let path = shape.path, !path.isEmpty else { return nil }
        let scale = UIScreen.main.scale
        guard !bounds.isEmpty, scale > 0 else { return nil }
        let w = (bounds.width*scale).rounded(.up), h = (bounds.height*scale).rounded(.up)
        guard w.isFinite, h.isFinite, max(w,h) <= 16384, w*h <= 12000000,
              let ctx = CGContext(stWidth:Int(w),height:Int(h)) else { return nil }
        ctx.scaleBy(x:scale,y:scale)
        ctx.translateBy(x:-bounds.minX,y:-bounds.minY)
        ctx.concatenate(stLocalMatrix)
        shape.draw(in:ctx)
        return ctx.hasDrawing ? ctx.makeImage()?.pngData() : nil
    }
    func render(in context:CGContext) { stRender(context,1) }
    private func stRender(_ ctx:CGContext,_ parentAlpha:CGFloat) {
        guard !isHidden,opacity>0 else { return }
        let alpha=CGFloat(opacity)*parentAlpha
        displayIfNeeded()
        ctx.saveGState()
        defer { ctx.restoreGState() }
        ctx.setAlpha(alpha)
        let outline=CGPath(roundedRect:bounds,cornerWidth:cornerRadius,cornerHeight:cornerRadius,transform:nil)
        if masksToBounds { ctx.addPath(outline);ctx.clip() }
        if let backgroundColor { ctx.setFillColor(backgroundColor); ctx.addPath(outline); ctx.fillPath() }
        let owner=stView ?? UIView()
        if let image=owner.stContent(self) {
            ctx.saveGState()
            ctx.translateBy(x:0,y:bounds.minY+bounds.maxY)
            ctx.scaleBy(x:1,y:-1)
            ctx.draw(image,in:bounds)
            ctx.restoreGState()
        }
        for item in children.sorted(by:{ $0.zPosition<$1.zPosition }) {
            ctx.saveGState()
            ctx.concatenate(item.stLocalMatrix)
            item.stRender(ctx,alpha)
            ctx.restoreGState()
        }
        if let borderColor,borderWidth>0 {
            ctx.addPath(outline)
            ctx.setLineWidth(borderWidth)
            ctx.setStrokeColor(borderColor)
            ctx.strokePath()
        }
    }
}
