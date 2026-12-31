import Foundation

open class UIVisualEffect:NSObject {}

open class UIBlurEffect:UIVisualEffect {
    public enum Style:Int {
        case extraLight=0,light,dark,extraDark,regular,prominent
        case systemUltraThinMaterial,systemThinMaterial,systemMaterial,systemThickMaterial,systemChromeMaterial
        case systemUltraThinMaterialLight,systemThinMaterialLight,systemMaterialLight,systemThickMaterialLight,systemChromeMaterialLight
        case systemUltraThinMaterialDark,systemThinMaterialDark,systemMaterialDark,systemThickMaterialDark,systemChromeMaterialDark
    }
    public let style:Style
    public init(style:Style) { self.style=style }
    // CPU backdrop approximation, specified in points and resolved per trait environment.
    func backdrop(dark:Bool) -> [Double] {
        let n=style.rawValue
        let dim=n >= 16 || n == 2 || n == 3 || ((4...10).contains(n) && dark)
        let strength=n < 6 ? [2,1,1,3,2,3][n] : (n-6)%5
        let size=[8.0,12,16,20,16][strength]
        let tint=[0.18,0.32,0.54,0.73,0.62][strength]
        return [size,1.65,dim ? 0.075:0.995,tint]
    }
}

open class UIVibrancyEffect:UIVisualEffect {
    public enum Style:Int { case label,secondaryLabel,tertiaryLabel,quaternaryLabel,fill,secondaryFill,tertiaryFill,separator }
    public let blurEffect:UIBlurEffect
    public let style:Style
    public init(blurEffect:UIBlurEffect,style:Style = .label) {
        self.blurEffect=blurEffect
        self.style=style
    }
}

open class UIVisualEffectView:UIView {
    public let contentView=UIView()
    open var effect:UIVisualEffect? { didSet { setNeedsDisplay() } }
    public init(effect:UIVisualEffect?) {
        self.effect=effect
        super.init(frame:.zero)
        addSubview(contentView)
    }
    public override init(frame:CGRect) {
        super.init(frame:frame)
        contentView.frame=bounds
        addSubview(contentView)
    }
    public required init?(coder:NSCoder) { super.init(coder:coder) }
    open override func layoutSubviews() {
        super.layoutSubviews()
        contentView.frame=bounds
    }
}

final class STSnapshot:UIView {
    let source:[String:Any]
    init(_ view:UIView) {
        var value=view.stNode()
        value["frame"]=[0,0,view.bounds.width,view.bounds.height] as [CGFloat]
        value["alpha"]=1
        value.removeValue(forKey:"transform")
        source=value
        super.init(frame:CGRect(origin:.zero,size:view.bounds.size))
        isUserInteractionEnabled=false
    }
    required init?(coder:NSCoder) { return nil }
}

extension UIView {
    public func snapshotView(afterScreenUpdates updates:Bool) -> UIView? {
        if updates { layoutIfNeeded() }
        return STSnapshot(self)
    }
    public func resizableSnapshotView(from rect:CGRect,afterScreenUpdates updates:Bool,withCapInsets capInsets:UIEdgeInsets) -> UIView? {
        guard let source=snapshotView(afterScreenUpdates:updates) else { return nil }
        let result=UIView(frame:CGRect(origin:.zero,size:rect.size))
        source.frame.origin=CGPoint(x:-rect.minX,y:-rect.minY)
        result.addSubview(source)
        result.clipsToBounds=true
        return result
    }
}

public enum UIAccessibility {
    public struct Notification:RawRepresentable,Hashable {
        public let rawValue:UInt32
        public init(rawValue:UInt32) { self.rawValue=rawValue }
        public static let screenChanged=Self(rawValue:1000)
        public static let layoutChanged=Self(rawValue:1001)
        public static let announcement=Self(rawValue:1008)
        public static let pageScrolled=Self(rawValue:1009)
    }
    public static let voiceOverStatusDidChangeNotification = NSNotification.Name("UIAccessibilityVoiceOverStatusDidChangeNotification")
    public static let speakSelectionStatusDidChangeNotification = NSNotification.Name("UIAccessibilitySpeakSelectionStatusDidChangeNotification")
    public static let boldTextStatusDidChangeNotification = NSNotification.Name("UIAccessibilityBoldTextStatusDidChangeNotification")
    public static let reduceMotionStatusDidChangeNotification = NSNotification.Name("UIAccessibilityReduceMotionStatusDidChangeNotification")
    public static let reduceTransparencyStatusDidChangeNotification = NSNotification.Name("UIAccessibilityReduceTransparencyStatusDidChangeNotification")
    public static var isVoiceOverRunning=false { didSet { changed(voiceOverStatusDidChangeNotification) } }
    public static var isBoldTextEnabled=false { didSet { changed(boldTextStatusDidChangeNotification) } }
    public static var isSpeakSelectionEnabled=false { didSet { changed(speakSelectionStatusDidChangeNotification) } }
    public static var isReduceMotionEnabled=false { didSet { changed(reduceMotionStatusDidChangeNotification) } }
    public static var isReduceTransparencyEnabled=false { didSet { changed(reduceTransparencyStatusDidChangeNotification) } }
    public static var isInvertColorsEnabled=false
    public static var prefersCrossFadeTransitions=false
    public static weak var focusedElement:AnyObject?
    private static func changed(_ name:NSNotification.Name) { NotificationCenter.default.post(name:name,object:nil) }
    public static func post(notification:Notification,argument:Any?) {
        if notification == .screenChanged || notification == .layoutChanged { focusedElement=argument as AnyObject? }
        NotificationCenter.default.post(name:NSNotification.Name("UIAccessibilityNotification.\(notification.rawValue)"),object:argument)
    }
    public static func convertToScreenCoordinates(_ rect:CGRect,in view:UIView) -> CGRect {
        CGRect(origin:view.convert(rect.origin,to:nil),size:rect.size)
    }
}

open class UIGlassEffect:UIVisualEffect {
    public enum Style:Int { case regular, clear }
    public let style:Style
    public var isInteractive=false
    public var tintColor:UIColor?
    public init(style:Style) { self.style=style }
}
open class UIGlassContainerEffect:UIVisualEffect {
    public var spacing:CGFloat=0
}
public enum UICornerRadius:Equatable {
    case fixed(CGFloat)
    case capsule
    func value(in bounds:CGRect) -> CGFloat {
        switch self {
        case .fixed(let value):return max(value,0)
        case .capsule:return min(bounds.width,bounds.height)/2
        }
    }
}
public struct UICornerConfiguration:Equatable {
    let values:[UICornerRadius]
    public static func corners(topLeftRadius:UICornerRadius,topRightRadius:UICornerRadius,bottomLeftRadius:UICornerRadius,bottomRightRadius:UICornerRadius)->Self {
        Self(values:[topLeftRadius,topRightRadius,bottomRightRadius,bottomLeftRadius])
    }
    public static func uniformRadius(_ value:UICornerRadius)->Self { Self(values:Array(repeating:value,count:4)) }
    public static var capsule:Self { .uniformRadius(.capsule) }
}
extension UIVisualEffectView {
    func stVisualEffect(_ node:inout [String:Any]) {
        let dark=traitCollection.userInterfaceStyle == .dark
        if let blur=effect as? UIBlurEffect { node["material"]=blur.backdrop(dark:dark) }
        if let glass=effect as? UIGlassEffect {
            var parameters:[String:Any]=["dark":dark,"clear":glass.style == .clear,"interactive":glass.isInteractive]
            if let color=glass.tintColor { parameters["tint"]=color.rgba }
            node["glass"]=parameters
        }
        if let container=effect as? UIGlassContainerEffect {
            node["glassSpacing"]=container.spacing
        }
    }
}
