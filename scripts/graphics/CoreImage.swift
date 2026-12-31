@_exported import Foundation
@_exported import CoreGraphics

public final class CIColor:NSObject {
    public let red,green,blue,alpha:CGFloat
    public init(red:CGFloat,green:CGFloat,blue:CGFloat,alpha:CGFloat = 1) {
        self.red=red
        self.green=green
        self.blue=blue
        self.alpha=alpha
    }
    public convenience init(cgColor:CGColor) {
        let c=cgColor.rgba
        self.init(red:c[0],green:c[1],blue:c[2],alpha:c[3])
    }
    public static let white=CIColor(red:1,green:1,blue:1)
    public static let black=CIColor(red:0,green:0,blue:0)
    public static let clear=CIColor(red:0,green:0,blue:0,alpha:0)
}

public struct CIContextOption:RawRepresentable,Hashable {
    public let rawValue:String
    public init(rawValue:String) { self.rawValue=rawValue }
    public static let useSoftwareRenderer=Self(rawValue:"useSoftwareRenderer")
    public static let workingColorSpace=Self(rawValue:"workingColorSpace")
    public static let outputColorSpace=Self(rawValue:"outputColorSpace")
    public static let cacheIntermediates=Self(rawValue:"cacheIntermediates")
}

// Deferred image operations are evaluated in the requested region in CI's
// lower-left coordinates. Crops do not allocate intermediate bitmaps.
public final class CIImage:NSObject {
    public let extent:CGRect
    fileprivate let paint:(CGContext,CGRect)->Void
    private init(_ extent:CGRect,paint:@escaping (CGContext,CGRect)->Void) {
        self.extent=extent
        self.paint=paint
    }
    public convenience init(cgImage:CGImage) {
        let rect=CGRect(x:0,y:0,width:cgImage.width,height:cgImage.height)
        self.init(rect) { context,_ in context.draw(cgImage,in:rect) }
    }
    public convenience init?(data:Data) {
        guard let cg=CGImage(png:data) else { return nil }
        self.init(cgImage:cg)
    }
    public convenience init(color:CIColor) {
        self.init(.infinite) { context,rect in
            context.setFillColor(CGColor(red:color.red,green:color.green,blue:color.blue,alpha:color.alpha))
            context.fill(rect)
        }
    }
    public static func empty() -> CIImage { CIImage(.null) { _,_ in } }
    public func cropped(to rect:CGRect) -> CIImage {
        let result=extent.intersection(rect)
        return CIImage(result) { context,region in
            let visible=region.intersection(result)
            if visible.isEmpty { return }
            context.saveGState()
            context.clip(to:visible)
            self.paint(context,visible)
            context.restoreGState()
        }
    }
    public func transformed(by transform:CGAffineTransform) -> CIImage {
        let bounds=extent.isInfinite ? extent:extent.applying(transform)
        return CIImage(bounds) { context,region in
            context.saveGState()
            context.concatenate(transform)
            self.paint(context,region.applying(transform.inverted()))
            context.restoreGState()
        }
    }
    public func composited(over background:CIImage) -> CIImage {
        CIImage(background.extent.union(extent)) { context,region in
            context.saveGState()
            background.paint(context,region)
            context.restoreGState()
            self.paint(context,region)
        }
    }
}

public final class CIContext:NSObject {
    public override init() { super.init() }
    public init(options:[CIContextOption:Any]?) { super.init() }
    public func createCGImage(_ image:CIImage,from rect:CGRect) -> CGImage? {
        let bounds=rect.integral
        guard !bounds.isEmpty,!bounds.isInfinite,bounds.width<=16384,bounds.height<=16384,
              let context=CGContext(stWidth:Int(bounds.width),height:Int(bounds.height)) else { return nil }
        context.translateBy(x:-bounds.minX,y:bounds.maxY)
        context.scaleBy(x:1,y:-1)
        image.paint(context,bounds)
        return context.makeImage()
    }
}
