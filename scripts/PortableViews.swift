// CPU subset. Unsupported view APIs should produce compiler errors.
@_exported import Foundation
#if ST_GRAPHICS
@_exported import CoreText
#endif
#if ST_SEPARATE_MODULES
@_exported import ObjectiveC
@_exported import AudioToolbox
@_exported import CoreGraphics
#elseif canImport(CoreGraphics)
import CoreGraphics
#endif

func stJSON(_ value: Any) -> Any {
    if let items = value as? [String:Any] { return items.mapValues(stJSON) }
    if let items = value as? [Any] { return items.map(stJSON) }
    if let number = value as? CGFloat { return Double(number) }
    return value
}

public final class UIColor: Hashable {
    public static func ==(a:UIColor,b:UIColor) -> Bool { a.rgba == b.rgba }
    public func hash(into hasher:inout Hasher) { hasher.combine(rgba) }
    public func isEqual(_ other:Any?) -> Bool { (other as? UIColor) == self }
    let rgba: [CGFloat]
    init(red: CGFloat, green: CGFloat, blue: CGFloat, alpha: CGFloat) {
        rgba = [red, green, blue, alpha]
    }
    convenience init(white: CGFloat, alpha: CGFloat) {
        self.init(red: white, green: white, blue: white, alpha: alpha)
    }
    // Prefer a project-defined RGB initializer over this legacy scene helper.
    @_disfavoredOverload convenience init(rgb: UInt32, alpha: CGFloat = 1) {
        self.init(red: CGFloat(rgb >> 16 & 255)/255, green: CGFloat(rgb >> 8 & 255)/255,
                  blue: CGFloat(rgb & 255)/255, alpha: alpha)
    }
    func withAlphaComponent(_ a: CGFloat) -> UIColor {
        UIColor(red: rgba[0], green: rgba[1], blue: rgba[2], alpha: a)
    }
    #if ST_GRAPHICS
    public var cgColor: CGColor { CGColor(red:rgba[0],green:rgba[1],blue:rgba[2],alpha:rgba[3]) }
    public convenience init(cgColor:CGColor) {
        self.init(red:cgColor.rgba[0],green:cgColor.rgba[1],blue:cgColor.rgba[2],alpha:cgColor.rgba[3])
    }
    #else
    var cgColor: UIColor { self }
    #endif
    static let clear = UIColor(white: 0, alpha: 0)
    static let white = UIColor(white: 1, alpha: 1)
    static let black = UIColor(white: 0, alpha: 1)
    static let red = UIColor(rgb: 0xff0000)
    static let blue = UIColor(rgb: 0x0000ff)
    static let green = UIColor(rgb: 0x00ff00)
    static let gray = UIColor(white: 0.5, alpha: 1)
}

open class UIPasteboard {
    public static let general = UIPasteboard()
    public private(set) var changeCount = 0
    private var storedString: String?
    public var string: String? {
        get { storedString }
        set {
            if storedString != newValue {
                storedString = newValue
                changeCount += 1
            }
        }
    }
    public var strings: [String]? {
        get { storedString.map { [$0] } }
        set { string = newValue?.first }
    }
    public var hasStrings: Bool { !(storedString ?? "").isEmpty }
    public func setString(_ value: String) { string = value }
    public func setStrings(_ values: [String]) { string = values.first }
}
public class UIScreen {
    public static let main = UIScreen()
    private let env = ProcessInfo.processInfo.environment
    public var maximumFramesPerSecond: Int { 60 }
    public var scale: CGFloat { CGFloat(Double(env["ST_SCALE"] ?? "1") ?? 1) }
    public var bounds: CGRect {
        CGRect(x:0,y:0,width:Int(env["ST_WIDTH"] ?? "0") ?? 0,height:Int(env["ST_HEIGHT"] ?? "0") ?? 0)
    }
}
#if !ST_GRAPHICS
open class CALayer: STAssociated {
    public init() {}
    public let stAssociations = STAssociations()
    public var contents: Any?
    public var contentsScale: CGFloat = 1
    public var shouldRasterize = false
    public var rasterizationScale: CGFloat = 1
    var frame = CGRect.zero
    var opacity: Float = 1
    private(set) var sublayers: [CALayer] = []
    weak var superlayer: CALayer?
    func addSublayer(_ child: CALayer) {
        child.removeFromSuperlayer()
        sublayers.append(child)
        child.superlayer = self
    }
    func removeFromSuperlayer() {
        superlayer?.sublayers.removeAll { $0 === self }
        superlayer = nil
    }
    func stNode() -> [String:Any] {
        let v = UIView(frame:frame)
        v.alpha = CGFloat(opacity)
        v.layer = self
        return v.stNode()
    }
    var cornerRadius: CGFloat = 0
    var borderWidth: CGFloat = 0
    #if ST_GRAPHICS
    public var layerTintColor: CGColor?
    public var contentsCenter = CGRect(x:0,y:0,width:1,height:1)
    var borderColor: CGColor?
    var backgroundColor: CGColor?
    #else
    var borderColor: UIColor?
    var backgroundColor: UIColor?
    #endif
    var masksToBounds = false
}

#endif

protocol STBackingNode: AnyObject {
    var view: UIView { get }
    func layout()
    #if ST_GRAPHICS
    func point(inside point:CGPoint,with event:UIEvent?) -> Bool
    func touchesBegan(_ touches:Set<UITouch>,with event:UIEvent?)
    func touchesMoved(_ touches:Set<UITouch>,with event:UIEvent?)
    func touchesEnded(_ touches:Set<UITouch>,with event:UIEvent?)
    func touchesCancelled(_ touches:Set<UITouch>?,with event:UIEvent?)
    func stHierarchy(_ entered:Bool)
    func stDraw(_ bounds:CGRect)
    #endif
    func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView?
}
public class UIEvent {
    #if ST_GRAPHICS
    public enum EventType:Int { case touches,motion,remoteControl,presses,scroll,hover,transform }
    public var type:EventType = .touches
    public var buttonMask:UIEventButtonMask=[]
    public enum EventSubtype:Int { case none,motionShake }
    #endif
    public var timestamp:TimeInterval { CACurrentMediaTime() }
    public internal(set) var allTouches:Set<UITouch>?
    public init() {}
}
open class UIResponder:NSObject {
    open var next:UIResponder? { nil }
    open var canBecomeFirstResponder:Bool { false }
    open var canResignFirstResponder:Bool { true }
    #if ST_GRAPHICS
    open var keyCommands:[UIKeyCommand]? { nil }
    open var inputView:UIView?
    open var inputAccessoryView:UIView?
    open func reloadInputViews() {
        if isFirstResponder { NotificationCenter.default.post(name:NSNotification.Name("UIResponderReloadInputViews"),object:self) }
    }
    #endif
    static weak var current:UIResponder?
    open var isFirstResponder:Bool { UIResponder.current === self }
    @discardableResult open func becomeFirstResponder()->Bool {
        guard canBecomeFirstResponder else { return false }
        if let old=UIResponder.current, !old.resignFirstResponder() { return false }
        UIResponder.current=self
        #if ST_GRAPHICS
        if self is UITextField { NotificationCenter.default.post(name:UITextField.textDidBeginEditingNotification,object:self) }
        if self is UITextView { NotificationCenter.default.post(name:UITextView.textDidBeginEditingNotification,object:self) }
        #endif
        return true
    }
    @discardableResult open func resignFirstResponder()->Bool {
        guard canResignFirstResponder else { return false }
        if isFirstResponder {
            UIResponder.current=nil
            #if ST_GRAPHICS
            if self is UITextField { NotificationCenter.default.post(name:UITextField.textDidEndEditingNotification,object:self) }
            if self is UITextView { NotificationCenter.default.post(name:UITextView.textDidEndEditingNotification,object:self) }
            #endif
        }
        return true
    }
    open func touchesBegan(_ touches:Set<UITouch>,with event:UIEvent?) {}
    open func touchesMoved(_ touches:Set<UITouch>,with event:UIEvent?) {}
    open func touchesEnded(_ touches:Set<UITouch>,with event:UIEvent?) {}
    open func touchesCancelled(_ touches:Set<UITouch>,with event:UIEvent?) {}
    open func accessibilityActivate()->Bool { false }
    open func accessibilityPerformEscape()->Bool { false }
    #if ST_SEPARATE_MODULES
    open func canPerformAction(_ action:Selector,withSender sender:Any?) -> Bool { false }
    open func target(forAction action:Selector,withSender sender:Any?) -> Any? {
        if canPerformAction(action,withSender:sender) { return self }
        return next?.target(forAction:action,withSender:sender)
    }
    #endif
}
open class UIView: UIResponder, STAssociated {
    public let stAssociations = STAssociations()
    open override var next:UIResponder? { superview }
    #if ST_GRAPHICS
    open var transform:CGAffineTransform {
        get { layer.affineTransform() }
        set { layer.setAffineTransform(newValue) }
    }
    open var frame:CGRect { get { layer.frame } set { layer.frame=newValue } }
    open var bounds:CGRect { get { layer.bounds } set { layer.bounds=newValue } }
    open var center:CGPoint { get { layer.position } set { layer.position=newValue } }
    open class var layerClass:AnyClass { CALayer.self }
    public internal(set) var layer = CALayer()
    #if ST_OBJC
    var stNativePeerView:STObject?
    #endif
    #else
    var transform = CGAffineTransform.identity
    var frame: CGRect
    var bounds: CGRect {
        get { CGRect(origin: stOrigin, size: frame.size) }
        set { stOrigin = newValue.origin; frame.size = newValue.size }
    }
    var center: CGPoint {
        get { CGPoint(x: frame.midX, y: frame.midY) }
        set { frame.origin = CGPoint(x: newValue.x-frame.width/2, y: newValue.y-frame.height/2) }
    }
    private var stOrigin = CGPoint.zero
    var layer = CALayer()
    #endif
    weak var stOwner: STBackingNode?
    func toWindow(_ p: CGPoint) -> CGPoint {
        let local = CGPoint(x:p.x-bounds.midX,y:p.y-bounds.midY).applying(transform)
        let next = CGPoint(x:local.x+center.x,y:local.y+center.y)
        return superview?.toWindow(next) ?? next
    }
    func fromWindow(_ p: CGPoint) -> CGPoint {
        let parent = superview?.fromWindow(p) ?? p
        let local = CGPoint(x:parent.x-center.x,y:parent.y-center.y).applying(transform.inverted())
        return CGPoint(x:local.x+bounds.midX,y:local.y+bounds.midY)
    }
    func convert(_ point: CGPoint, to other: UIView?) -> CGPoint {
        let window = toWindow(point)
        return other?.fromWindow(window) ?? window
    }
    func convert(_ point: CGPoint, from other: UIView?) -> CGPoint {
        fromWindow(other?.toWindow(point) ?? point)
    }
    open func point(inside p: CGPoint, with event: UIEvent?) -> Bool {
        #if ST_GRAPHICS
        if let owner=stOwner { return owner.point(inside:p,with:event) }
        #endif
        return bounds.contains(p)
    }
    open func hitTest(_ p: CGPoint, with event: UIEvent?) -> UIView? {
        if let node = stOwner { return node.hitTest(p, with:event) }
        return stHit(p, event)
    }
    func stHit(_ p: CGPoint, _ event: UIEvent?) -> UIView? {
        guard isUserInteractionEnabled, !isHidden, alpha > 0.01, point(inside:p, with:event) else { return nil }
        for child in subviews.reversed() {
            if let hit = child.hitTest(convert(p,to:child),with:event) { return hit }
        }
        return self
    }
    var gestures: [UIGestureRecognizer] = []
    public var gestureRecognizers:[UIGestureRecognizer]? {
        get { gestures.isEmpty ? nil : gestures }
        set {
            for g in gestures { removeGestureRecognizer(g) }
            for g in newValue ?? [] { addGestureRecognizer(g) }
        }
    }
    open func gestureRecognizerShouldBegin(_ gestureRecognizer:UIGestureRecognizer) -> Bool { true }
    #if ST_GRAPHICS
    open func willMove(toWindow newWindow:UIWindow?) {}
    open func didAddSubview(_ subview:UIView) {}
    open func willRemoveSubview(_ subview:UIView) {}
    private func stBeforeWindow(_ destination:UIWindow?) {
        willMove(toWindow:destination)
        for subview in subviews { subview.stBeforeWindow(destination) }
    }
    private func stAfterWindow() {
        didMoveToWindow()
        for subview in subviews { subview.stAfterWindow() }
    }
    #endif
    open func didMoveToWindow() {}
    open func didMoveToSuperview() {}
    open func willMove(toSuperview newSuperview:UIView?) {}
    public func addGestureRecognizer(_ gesture: UIGestureRecognizer) {
        gesture.view?.removeGestureRecognizer(gesture)
        gestures.append(gesture)
        gesture.view = self
    }
    public func removeGestureRecognizer(_ gesture: UIGestureRecognizer) {
        gestures.removeAll { $0 === gesture }
        if gesture.view === self { gesture.view = nil }
    }
    @discardableResult public func stTap(_ point: CGPoint) -> Bool { stTouchPath([point]) }
    #if ST_GRAPHICS
    private var pendingTouch:STTouchSequence?
    @discardableResult public func stBeginTouch(_ point:CGPoint) -> Bool {
        if pendingTouch != nil { stCancelTouch() }
        pendingTouch=STTouchSequence(root:self,point:point)
        return pendingTouch != nil
    }
    public func stMoveTouch(_ point:CGPoint) { pendingTouch?.move(to:point) }
    @discardableResult public func stEndTouch() -> Bool {
        let sequence=pendingTouch
        pendingTouch=nil
        return sequence?.finish(cancelled:false) ?? false
    }
    public func stCancelTouch() {
        let sequence=pendingTouch
        pendingTouch=nil
        _=sequence?.finish(cancelled:true)
    }
    @discardableResult public func stTouchPath(_ points:[CGPoint]) -> Bool {
        guard let first=points.first, stBeginTouch(first) else { return false }
        for p in points.dropFirst() { stMoveTouch(p) }
        return stEndTouch()
    }
    #else
    @discardableResult public func stTouchPath(_ points: [CGPoint]) -> Bool {
        let event = UIEvent()
        guard let first = points.first, let hit = hitTest(first,with:event) else { return false }
        var active: [UIGestureRecognizer] = []
        var ancestor: UIView? = hit
        while let current = ancestor {
            active += current.gestures.filter { $0.isEnabled }
            ancestor = current.superview
        }
        let touch = UITouch()
        touch.windowPoint = toWindow(first)
        for g in active { g.reset(); g.touchesBegan([touch],with:event) }
        for point in points.dropFirst() {
            touch.windowPoint = toWindow(point)
            for g in active where g.state == .possible || g.state == .changed || g.state == .began {
                g.touchesMoved([touch],with:event)
            }
        }
        for g in active where g.state == .possible || g.state == .changed || g.state == .began {
            g.touchesEnded([touch],with:event)
        }
        let recognized = active.filter { $0.state == .ended }
        if recognized.contains(where: { $0.cancelsTouchesInView }) { return true }
        if let control = hit as? UIControl, hitTest(points.last!,with:event) === hit {
            return control.stActivate(touch) || !recognized.isEmpty
        }
        return !recognized.isEmpty
    }
    #endif
    open func sizeThatFits(_ size: CGSize) -> CGSize { bounds.size }
    func sizeToFit() { frame.size = sizeThatFits(CGSize(width:CGFloat.greatestFiniteMagnitude,height:CGFloat.greatestFiniteMagnitude)) }
    #if ST_GRAPHICS
    var backgroundColor: UIColor? {
        get { layer.backgroundColor.map(UIColor.init(cgColor:)) }
        set { layer.backgroundColor = newValue?.cgColor }
    }
    #else
    var backgroundColor: UIColor? {
        get { layer.backgroundColor }
        set { layer.backgroundColor = newValue }
    }
    #endif
    var clipsToBounds: Bool {
        get { layer.masksToBounds }
        set { layer.masksToBounds = newValue }
    }
    #if ST_GRAPHICS
    open var isHidden:Bool { get { layer.isHidden } set { layer.isHidden=newValue } }
    open var alpha:CGFloat { get { CGFloat(layer.opacity) } set { layer.opacity=Float(newValue) } }
    #else
    var isHidden = false
    var alpha: CGFloat = 1
    #endif
    open var isUserInteractionEnabled = true
    public enum ContentMode: String { case scaleToFill, scaleAspectFit, scaleAspectFill, center }
    public var contentMode: ContentMode = .scaleToFill {
        didSet {
            #if ST_GRAPHICS
            switch contentMode {
            case .scaleToFill: layer.contentsGravity = .resize
            case .scaleAspectFit: layer.contentsGravity = .resizeAspect
            case .scaleAspectFill: layer.contentsGravity = .resizeAspectFill
            case .center: layer.contentsGravity = .center
            }
            #endif
        }
    }
    var tag = 0
    private(set) var subviews: [UIView] = []
    private(set) weak var superview: UIView?
    public override convenience init() { self.init(frame:.zero) }
    public init(frame: CGRect = .zero) {
        #if ST_GRAPHICS
        super.init()
        let type:AnyClass=Self.layerClass
        if type == CAShapeLayer.self { layer=CAShapeLayer() }
        if type == CAGradientLayer.self { layer=CAGradientLayer() }
        if type == CATransformLayer.self { layer=CATransformLayer() }
        layer.stView=self
        #endif
        self.frame=frame
    }
    public required init?(coder: NSCoder) { fatalError("Storyboard loading is not supported") }
    open func removeFromSuperview() {
        #if ST_GRAPHICS
        let detached=window != nil && superview != nil
        if superview != nil {
            superview?.willRemoveSubview(self)
            if detached { stBeforeWindow(nil) }
            willMove(toSuperview:nil)
            stOwner?.stHierarchy(false)
            layer.removeFromSuperlayer()
        }
        #endif
        superview?.subviews.removeAll { $0 === self }
        superview = nil
        #if ST_GRAPHICS
        if detached { stAfterWindow() }
        #endif
        didMoveToSuperview()
    }
    func insertSubview(_ child: UIView, at index: Int) {
        if child.superview != nil { child.removeFromSuperview() }
        #if ST_GRAPHICS
        let attached=window != nil
        if attached { child.stBeforeWindow(window) }
        #endif
        child.willMove(toSuperview:self)
        child.superview = self
        #if ST_GRAPHICS
        if index < subviews.count { layer.insertSublayer(child.layer,below:subviews[index].layer) }
        else { layer.addSublayer(child.layer) }
        #endif
        subviews.insert(child, at:min(index,subviews.count))
        #if ST_GRAPHICS
        if attached { child.stAfterWindow() }
        didAddSubview(child)
        #endif
        child.didMoveToSuperview()
        #if ST_GRAPHICS
        child.stOwner?.stHierarchy(true)
        child.stSafeAreaDidChange()
        #endif
    }
    func addSubview(_ child: UIView) {
        insertSubview(child, at: subviews.count)
    }
    open func awakeFromNib() {}
    open func layoutSubviews() {}
    open var accessibilityElements: [Any]? = nil
    #if ST_GRAPHICS
    public struct AutoresizingMask:OptionSet {
        public let rawValue:UInt
        public init(rawValue:UInt) { self.rawValue=rawValue }
        public static let flexibleLeftMargin=Self(rawValue:1)
        public static let flexibleWidth=Self(rawValue:2)
        public static let flexibleRightMargin=Self(rawValue:4)
        public static let flexibleTopMargin=Self(rawValue:8)
        public static let flexibleHeight=Self(rawValue:16)
        public static let flexibleBottomMargin=Self(rawValue:32)
    }
    open var autoresizingMask:AutoresizingMask=[]
    open var translatesAutoresizingMaskIntoConstraints=true
    var stConstraints = [NSLayoutConstraint]()
    var stHugging: [Float] = [250,250]
    var stResistance: [Float] = [750,750]
    open var intrinsicContentSize: CGSize { CGSize(width:-1,height:-1) }
    open func invalidateIntrinsicContentSize() { setNeedsLayout() }
    public lazy var safeAreaLayoutGuide = UILayoutGuide(self)
    open var autoresizesSubviews=true
    public var window:UIWindow? { self as? UIWindow ?? superview?.window }
    public var accessibilityIgnoresInvertColors=false
    public var isMultipleTouchEnabled=false
    public var isExclusiveTouch=false
    public var accessibilityElementsHidden=false
    public var accessibilityIdentifier:String?
    open func accessibilityElementIsFocused()->Bool { UIAccessibility.focusedElement === self }
    public var stReservedRegions=[UIReservedRegion]()
    public internal(set) var interactions=[UIInteraction]()
    open var tintColor:UIColor!
    open var traitCollection:UITraitCollection { superview?.traitCollection ?? UITraitCollection.current }
    weak var stOwnerController:UIViewController?
    private var stSafeAreaOverride:UIEdgeInsets?
    private var stAdditionalSafeAreaInsets:UIEdgeInsets = .zero
    private var stLastSafeAreaInsets:UIEdgeInsets = .zero
    public var safeAreaInsets:UIEdgeInsets {
        get {
            var insets:UIEdgeInsets
            if let override = stSafeAreaOverride {
                insets = override
            } else if let superview {
                let parent = superview.safeAreaInsets
                let bounds = superview.bounds
                let frame = self.frame
                func overlap(_ parentInset:CGFloat,_ distance:CGFloat,_ length:CGFloat)->CGFloat {
                    max(0,min(length,parentInset-distance))
                }
                insets = UIEdgeInsets(
                    top: overlap(parent.top, frame.minY - bounds.minY, frame.height),
                    left: overlap(parent.left, frame.minX - bounds.minX, frame.width),
                    bottom: overlap(parent.bottom, bounds.maxY - frame.maxY, frame.height),
                    right: overlap(parent.right, bounds.maxX - frame.maxX, frame.width))
            } else {
                insets = .zero
            }
            insets.top += stAdditionalSafeAreaInsets.top
            insets.left += stAdditionalSafeAreaInsets.left
            insets.bottom += stAdditionalSafeAreaInsets.bottom
            insets.right += stAdditionalSafeAreaInsets.right
            return insets
        }
        set {
            stSafeAreaOverride = newValue
            stSafeAreaDidChange()
        }
    }
    open func safeAreaInsetsDidChange() {}
    func stSafeAreaDidChange() {
        stUpdateSafeArea()
        setNeedsLayout()
    }
    func stUpdateSafeArea() {
        let current = safeAreaInsets
        if current != stLastSafeAreaInsets {
            stLastSafeAreaInsets = current
            safeAreaInsetsDidChange()
        }
        stOwnerController?.stUpdateSafeAreaInsets(current)
        for child in subviews { child.stUpdateSafeArea() }
    }
    func stSetAdditionalSafeAreaInsets(_ insets:UIEdgeInsets) {
        stAdditionalSafeAreaInsets = insets
    }
    public var overrideUserInterfaceStyle:UIUserInterfaceStyle = .unspecified
    public var cornerConfiguration:UICornerConfiguration? { didSet { setNeedsDisplay() } }
    public var layoutMargins:UIEdgeInsets = .zero
    public var mask:UIView? { didSet { layer.mask=mask?.layer } }
    public func bringSubviewToFront(_ view:UIView) {
        guard let i=subviews.firstIndex(of:view) else { return }
        subviews.remove(at:i); subviews.append(view)
        layer.addSublayer(view.layer)
    }
    public func sendSubviewToBack(_ view:UIView) {
        guard let i=subviews.firstIndex(of:view) else { return }
        subviews.remove(at:i); subviews.insert(view,at:0)
        layer.insertSublayer(view.layer,at:0)
    }
    public func insertSubview(_ child:UIView,belowSubview other:UIView) {
        child.removeFromSuperview()
        insertSubview(child,at:subviews.firstIndex(of:other) ?? 0)
    }
    public func insertSubview(_ child:UIView,aboveSubview other:UIView) {
        child.removeFromSuperview()
        insertSubview(child,at:subviews.firstIndex(of:other).map { $0+1 } ?? subviews.count)
    }
    public func isDescendant(of view:UIView) -> Bool { self===view || superview?.isDescendant(of:view)==true }
    @discardableResult public func endEditing(_ force:Bool)->Bool {
        if isFirstResponder { return resignFirstResponder() }
        return subviews.contains { $0.endEditing(force) }
    }
    open var accessibilityCustomActions:[UIAccessibilityCustomAction]?
    open var accessibilityTraits:UIAccessibilityTraits=[]
    open func accessibilityScroll(_ direction:UIAccessibilityScrollDirection) -> Bool { false }
    #endif
    public var isOpaque = false
    public var isAccessibilityElement = false
    public var accessibilityLabel: String?
    public var accessibilityValue: String?
    public var accessibilityHint: String?
    open func draw(_ rect:CGRect) {}
    private var displayGeneration = 0
    public func setNeedsDisplay() { displayGeneration &+= 1 }
    public func setNeedsDisplay(_ rect:CGRect) { setNeedsDisplay() }
    public func layoutIfNeeded() {
        #if ST_GRAPHICS
        stSolveConstraints(self)
        #endif
        stLayoutTree()
    }
    private func stLayoutTree() {
        stOwner?.layout()
        layoutSubviews()
        for child in subviews { child.stLayoutTree() }
    }
    func setNeedsLayout() {}
    func stNode() -> [String:Any] {
        #if ST_GRAPHICS
        self.layer.displayIfNeeded()
        let layer = self.layer.stPresentation()
        let frame=layer.frame, bounds=layer.bounds
        let alpha=CGFloat(layer.opacity), isHidden=layer.isHidden
        let transform=layer.affineTransform()
        let children=layer.children.sorted { $0.zPosition < $1.zPosition }.map { $0.stNode() }
        #else
        let children=layer.sublayers.map { $0.stNode() } + subviews.map { $0.stNode() }
        #endif
        var node: [String: Any] = [
            "type": String(describing: type(of:self)), "frame":[frame.minX,frame.minY,frame.width,frame.height],
            "alpha":alpha, "hidden":isHidden, "clip":clipsToBounds, "radius":layer.cornerRadius,
            "border":layer.borderWidth, "origin":[bounds.minX,bounds.minY], "children":children]
        if transform != .identity {
            let t = transform
            node["transform"] = [t.a,t.b,t.c,t.d,t.tx,t.ty]
        }
        #if ST_GRAPHICS
        if let png = stRasterized(layer) { node["raster"] = png.base64EncodedString() }
        node["fill"] = layer.backgroundColor?.rgba
        if let config=cornerConfiguration { node["corners"]=config.values.map { $0.value(in:bounds) } }
        if let visual=self as? UIVisualEffectView { visual.stVisualEffect(&node) }
        if let snapshot = self as? STSnapshot { node["children"] = [snapshot.source] }
        if layer.anchorPoint != CGPoint(x:0.5,y:0.5) { node["anchor"]=[layer.anchorPoint.x,layer.anchorPoint.y] }
        let t=layer.transform
        if t.m14 != 0 || t.m24 != 0 || t.m44 != 1 {
            node["projection"]=[t.m11,t.m12,t.m21,t.m22,t.m41,t.m42,t.m14,t.m24,t.m44]
        }
        if let mask=layer.mask { node["mask"]=mask.stMaskNode(in:bounds) }
        if let c=layer.shadowColor, layer.shadowOpacity>0 {
            node["shadow"]=[layer.shadowOffset.width,layer.shadowOffset.height,layer.shadowRadius,CGFloat(layer.shadowOpacity)] + c.rgba
        }
        #else
        node["fill"] = backgroundColor?.rgba
        #endif
        node["stroke"] = layer.borderColor?.rgba
        if let label = self as? UILabel, let text = label.text {
            node["text"] = text
            node["color"] = label.textColor.rgba
            node["fontSize"] = label.font.pointSize
            node["weight"] = label.font.weight.rawValue
            node["alignment"] = label.textAlignment.rawValue
        }
        #if ST_GRAPHICS
        if let label=self as? UILabel,label.attributedText != nil { node.removeValue(forKey:"text") }
        #endif
        if let field = self as? UITextField {
            let empty = field.text?.isEmpty ?? true
            let placeholder = empty && field.placeholder != nil
            let rect = placeholder ? field.placeholderRect(forBounds: field.bounds)
                : field.isFirstResponder ? field.editingRect(forBounds: field.bounds)
                : field.textRect(forBounds: field.bounds)
            node["textRect"] = [rect.minX - field.bounds.minX, rect.minY - field.bounds.minY, rect.width, rect.height]
            node["text"] = placeholder ? field.placeholder ?? "" : field.text ?? ""
            if field.isFirstResponder {
                node["selection"] = [field.selection.location, field.selection.length]
                #if ST_GRAPHICS
                node["cursorColor"] = field.tintColor?.rgba
                #endif
            }
            node["color"] = field.textColor.rgba
            node["fontSize"] = field.font.pointSize
            node["weight"] = field.font.weight.rawValue
            node["alignment"] = field.textAlignment.rawValue
        }
        if let image = self as? UIImageView, let display = image.stDisplayImage, !display.name.isEmpty {
            node["tint"] = image.tintColor?.rgba
            node["asset"] = display.name
            node["mode"] = image.contentMode.rawValue
            #if ST_GRAPHICS
            node["imageSize"] = [display.size.width, display.size.height]
            #endif
        }
        return node
    }
}

#if ST_GRAPHICS
public typealias UIFont = CTFont
#else
public struct UIFont: Equatable {
    public func isEqual(_ other: UIFont) -> Bool { self == other }
    enum Weight: String { case regular = "Regular", medium = "Medium", semibold = "SemiBold", bold = "Bold" }
    let pointSize: CGFloat
    let weight: Weight
    static func systemFont(ofSize size: CGFloat, weight: Weight = .regular) -> UIFont {
        UIFont(pointSize: size, weight: weight)
    }
    static func boldSystemFont(ofSize size: CGFloat) -> UIFont { systemFont(ofSize: size, weight: .bold) }
}
#endif
public enum NSTextAlignment: String { case left, right, center, natural, justified }
#if os(Linux)
public class NSParagraphStyle {
    public fileprivate(set) var alignment: NSTextAlignment = .natural
    public fileprivate(set) var headIndent: CGFloat = 0
}
public class NSMutableParagraphStyle: NSParagraphStyle {
    public override var headIndent: CGFloat {
        get { super.headIndent }
        set { super.headIndent = newValue }
    }
    public override var alignment: NSTextAlignment {
        get { super.alignment }
        set { super.alignment = newValue }
    }
}
extension NSAttributedString.Key {
    public static let font = Self("NSFont")
    public static let foregroundColor = Self("NSColor")
    public static let paragraphStyle = Self("NSParagraphStyle")
}
extension NSMutableString {
    public convenience init(stEmpty: Void = ()) { self.init(capacity:0) }
}
extension NSMutableAttributedString {
    public convenience init() { self.init(string:"") }
}
#endif
class UILabel: UIView {
    override init(frame: CGRect = .zero) { super.init(frame:frame); isUserInteractionEnabled = false }
    required init?(coder: NSCoder) { fatalError() }
    override func sizeThatFits(_ size: CGSize) -> CGSize {
        #if ST_GRAPHICS
        if let value=attributedText {
            return value.boundingRect(with:size,options:.usesLineFragmentOrigin,context:nil).size
        }
        #endif
        return stMeasure(text ?? "",font,size)
    }
    #if ST_GRAPHICS
    override var intrinsicContentSize: CGSize {
        sizeThatFits(CGSize(width:CGFloat.greatestFiniteMagnitude,height:CGFloat.greatestFiniteMagnitude))
    }
    var numberOfLines:Int=1
    var attributedText:NSAttributedString? { didSet { text=attributedText?.string; setNeedsDisplay() } }
    override func draw(_ rect:CGRect) {
        if let value=attributedText {
            let r=value.boundingRect(with:rect.size,options:.usesLineFragmentOrigin,context:nil)
            value.draw(with:CGRect(x:rect.minX,y:rect.midY-r.height*0.5,width:rect.width,height:r.height),options:.usesLineFragmentOrigin,context:nil)
        }
    }
    #endif
    var text: String?
    var textColor = UIColor.black
    var font = UIFont.systemFont(ofSize: 17)
    var textAlignment = NSTextAlignment.left
}
#if !ST_GRAPHICS
struct UIImage {
    let name: String
    init?(named: String) { name = named }
}
#endif
class UIImageView: UIView {
    override init(frame: CGRect = .zero) { super.init(frame:frame); isUserInteractionEnabled = false }
    required init?(coder: NSCoder) { fatalError() }
    var image: UIImage?
    #if !ST_GRAPHICS
    var tintColor: UIColor?
    #endif
    #if ST_GRAPHICS
    override var intrinsicContentSize: CGSize { image?.size ?? super.intrinsicContentSize }
    var highlightedImage:UIImage?
    var isHighlighted=false
    var stDisplayImage:UIImage? { isHighlighted ? highlightedImage ?? image : image }
    init(image:UIImage?) {
        self.image=image
        super.init(frame:CGRect(origin:.zero,size:image?.size ?? .zero))
        isUserInteractionEnabled=false
    }
    init(image:UIImage?,highlightedImage:UIImage?) {
        self.image=image
        self.highlightedImage=highlightedImage
        super.init(frame:CGRect(origin:.zero,size:image?.size ?? highlightedImage?.size ?? .zero))
        isUserInteractionEnabled=false
    }
    #else
    var stDisplayImage:UIImage? { image }
    convenience init(image: UIImage?) { self.init(frame: .zero); self.image = image }
    #endif
}

#if !ST_GRAPHICS
class UIViewController {
    var view = UIView()
    func loadView() {}
    func viewDidLoad() {}
    func viewWillLayoutSubviews() {}
    func viewDidLayoutSubviews() {}
}
#endif

func stRender(_ root: Any, width: CGFloat, height: CGFloat) -> [String:Any] {
    if let node = root as? STBackingNode { return stRender(node.view,width:width,height:height) }
    let controller = root as? UIViewController
    #if ST_GRAPHICS
    controller?.loadViewIfNeeded()
    #else
    controller?.loadView()
    #endif
    guard let v = controller?.view ?? (root as? UIView) else { fatalError("Expected view or controller") }
    v.frame = CGRect(x: 0, y: 0, width: width, height: height)
    #if !ST_GRAPHICS
    controller?.viewDidLoad()
    #endif
    controller?.viewWillLayoutSubviews()
    v.layoutIfNeeded()
    controller?.viewDidLayoutSubviews()
    return v.stNode()
}

// Controls dispatch closures synchronously on the Swift driver's thread.
public class UITouch: NSObject {
    var windowPoint = CGPoint.zero
    var previousPoint = CGPoint.zero
    public internal(set) weak var view:UIView?
    public internal(set) var timestamp:TimeInterval = CACurrentMediaTime()
    public internal(set) var tapCount=1
    public enum TouchType:Int { case direct,indirect,pencil,indirectPointer }
    public internal(set) var type:TouchType = .direct
    public enum Phase { case began, moved, stationary, ended, cancelled }
    public internal(set) var phase:Phase = .began
    public func previousLocation(in view:UIView?) -> CGPoint {
        view?.convert(previousPoint,from:nil) ?? previousPoint
    }
    public func location(in view: UIView?) -> CGPoint {
        view?.convert(windowPoint, from:nil) ?? windowPoint
    }
}
open class UIGestureRecognizer {
    public enum State { case possible, began, changed, ended, cancelled, failed
        public static var recognized: Self { .ended }
    }
    public fileprivate(set) weak var view: UIView?
    public var isEnabled = true
    public var cancelsTouchesInView = true
    public var requiresExclusiveTouchType = true
    public var allowedTouchTypes:[NSNumber] = []
    #if ST_SEPARATE_MODULES
    var targets=[STTarget]()
    public init(target:Any?,action:Selector?) {
        if let action { targets=[STTarget(target,action)] }
    }
    #endif
    #if ST_GRAPHICS
    public weak var delegate:UIGestureRecognizerDelegate?
    var stLocation=CGPoint.zero
    var stCount=0
    open func location(in other:UIView?) -> CGPoint { other?.convert(stLocation,from:nil) ?? stLocation }
    public var numberOfTouches:Int { stCount }
    public func location(ofTouch index:Int,in other:UIView?)->CGPoint { location(in:other) }
    open func canPrevent(_ other:UIGestureRecognizer)->Bool { true }
    open func canBePrevented(by other:UIGestureRecognizer)->Bool { true }
    public var delaysTouchesBegan=false
    public var delaysTouchesEnded=true
    #endif
    public var stHandler: ((UIGestureRecognizer) -> Void)?
    public var state: State = .possible {
        didSet {
            if state == .ended || state == .began || state == .changed || state == .cancelled {
                stHandler?(self)
                #if ST_SEPARATE_MODULES
                for target in targets { target.send(self) }
                #endif
            }
        }
    }
    public init() {}
    open func reset() { state = .possible }
    open func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {}
    open func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent) {}
    open func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {}
    open func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent) { state = .cancelled }
}
open class UITapGestureRecognizer: UIGestureRecognizer {
    private var start: CGPoint?
    open override func reset() { super.reset(); start = nil }
    open override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
        start = touches.first?.location(in:view)
    }
    open override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent) {
        if let a = start, let b = touches.first?.location(in:view), hypot(a.x-b.x,a.y-b.y) > 10 { state = .failed }
    }
    open override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
        if state == .possible && start != nil { state = .ended }
    }
}
open class UIControl: UIView {
    public internal(set) var isTracking=false
    open func beginTracking(_ touch: UITouch, with event: UIEvent?) -> Bool { isEnabled }
    open func continueTracking(_ touch:UITouch,with event:UIEvent?) -> Bool { isEnabled }
    open func endTracking(_ touch: UITouch?, with event: UIEvent?) {}
    open func cancelTracking(with event: UIEvent?) {}
    open override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) { cancelTracking(with:event) }
    public struct Event: OptionSet {
        public let rawValue: Int
        public init(rawValue:Int) { self.rawValue=rawValue }
        public static let touchDown = Event(rawValue:1)
        public static let touchDownRepeat = Event(rawValue:2)
        public static let touchDragInside = Event(rawValue:4)
        public static let touchDragOutside = Event(rawValue:8)
        public static let touchDragEnter = Event(rawValue:16)
        public static let touchDragExit = Event(rawValue:32)
        public static let touchUpOutside = Event(rawValue:128)
        public static let touchCancel = Event(rawValue:256)
        public static let allEvents = Event(rawValue:0xffffffff)
        public static let allTouchEvents = Event(rawValue:0xfff)
        public static let touchUpInside = Event(rawValue:64)
        public static let valueChanged = Event(rawValue:4096)
        public static let editingChanged = Event(rawValue:131072)
        public static let primaryActionTriggered = Event(rawValue:8192)
    }
    public struct State: OptionSet {
        public let rawValue: Int
        public init(rawValue:Int) { self.rawValue=rawValue }
        public static let normal = State([])
        public static let highlighted = State(rawValue:1)
        public static let disabled = State(rawValue:2)
        public static let selected = State(rawValue:4)
    }
    private var handlers: [(Event, () -> Void)] = []
    #if ST_SEPARATE_MODULES
    private var targets=[(Event,STTarget)]()
    public func addTarget(_ target:Any?,action:Selector,for events:Event) {
        removeTarget(target,action:action,for:events)
        targets.append((events,STTarget(target,action)))
    }
    public func removeTarget(_ target:Any?,action:Selector?,for events:Event) {
        targets=targets.compactMap { flags,item in
            let rest=item.matches(target,action) ? flags.subtracting(events) : flags
            return rest.isEmpty ? nil : (rest,item)
        }
    }
    #endif
    open var isEnabled = true
    open var isSelected = false
    open var isHighlighted = false
    func addAction(_ action: UIAction, for events: Event) {
        handlers.append((events, { action.invoke() }))
    }
    public func sendActions(for events: Event) {
        for (flags, body) in handlers where !flags.intersection(events).isEmpty { body() }
        #if ST_SEPARATE_MODULES
        for (flags,target) in targets where !flags.intersection(events).isEmpty { target.send(self,event:UIEvent()) }
        #endif
    }
    func stActivate(_ touch: UITouch = UITouch()) -> Bool {
        guard isEnabled, beginTracking(touch,with:nil) else { return false }
        isHighlighted = true
        sendActions(for:.touchDown)
        endTracking(touch,with:nil)
        isHighlighted = false
        sendActions(for:[.touchUpInside,.primaryActionTriggered])
        return true
    }
}
final class UIAction {
    let handler: (UIAction) -> Void
    init(handler: @escaping (UIAction) -> Void) { self.handler = handler }
    func invoke() { handler(self) }
}
open class UIButton: UIControl {
    public convenience init() { self.init(frame:.zero) }
    private let title = UILabel()
    var titleLabel: UILabel? { title }
    #if ST_GRAPHICS
    open override var intrinsicContentSize: CGSize {
        let size = title.intrinsicContentSize
        return CGSize(width:size.width,height:size.height+12)
    }
    #endif
    public override init(frame: CGRect) {
        super.init(frame:frame)
        title.textAlignment = .center
        addSubview(title)
    }
    public required init?(coder:NSCoder) { fatalError() }
    func setTitle(_ value: String?, for state: State) {
        precondition(state == .normal)
        title.text = value
    }
    func setTitleColor(_ value: UIColor?, for state: State) {
        precondition(state == .normal)
        title.textColor = value ?? .black
    }
    public override func layoutSubviews() { title.frame = bounds }
}
protocol UITextFieldDelegate: AnyObject {
    func textField(_ textField: UITextField, shouldChangeCharactersIn range: NSRange, replacementString string: String) -> Bool
}
extension UITextFieldDelegate {
    func textField(_ textField: UITextField, shouldChangeCharactersIn range: NSRange, replacementString string: String) -> Bool { true }
}
public enum UITextAutocorrectionType: Int { case `default`, no, yes }
public enum UITextAutocapitalizationType: Int { case none, words, sentences, allCharacters }
open class UITextField: UIControl {
    public var autocorrectionType: UITextAutocorrectionType = .default
    public var autocapitalizationType: UITextAutocapitalizationType = .sentences
    open override var canBecomeFirstResponder:Bool { isEnabled }
    open override func endTracking(_ touch: UITouch?, with event: UIEvent?) {
        super.endTracking(touch, with: event)
        if let touch, !isFirstResponder, point(inside: touch.location(in: self), with: event) {
            becomeFirstResponder()
        }
    }
    open func textRect(forBounds bounds:CGRect)->CGRect { bounds }
    open func editingRect(forBounds bounds:CGRect)->CGRect { textRect(forBounds:bounds) }
    open func placeholderRect(forBounds bounds:CGRect)->CGRect { textRect(forBounds:bounds) }
    #if ST_GRAPHICS
    public var keyboardAppearance:UIKeyboardAppearance = .default
    public var keyboardType:UIKeyboardType = .default
    public var returnKeyType:UIReturnKeyType = .default
    public override func reloadInputViews() { super.reloadInputViews(); setNeedsLayout() }
    #endif
    weak var delegate: UITextFieldDelegate?
    fileprivate var selection = NSRange(location: 0, length: 0)
    var text: String? = "" {
        didSet { selection = NSRange(location: text?.utf16.count ?? 0, length: 0) }
    }
    open func selectAll(_ sender: Any?) {
        selection = NSRange(location: 0, length: text?.utf16.count ?? 0)
    }
    var placeholder: String?
    var font = UIFont.systemFont(ofSize:17)
    var textColor = UIColor.black
    var textAlignment = NSTextAlignment.left
    public func insertText(_ value: String) {
        replaceText(selection, value)
    }
    public func deleteBackward() {
        if selection.length > 0 { replaceText(selection, ""); return }
        guard let current = text, let cursor = Range(selection, in: current)?.lowerBound,
              cursor > current.startIndex else { return }
        replaceText(NSRange(current.index(before: cursor)..<cursor, in: current), "")
    }
    private func replaceText(_ range: NSRange, _ value: String) {
        let current = text ?? ""
        guard isEnabled, let span = Range(range, in: current),
              delegate?.textField(self, shouldChangeCharactersIn: range, replacementString: value) ?? true,
              (text ?? "") == current else { return }
        let updated = current.replacingCharacters(in: span, with: value)
        text = updated
        let caret = NSRange(location: range.location + value.utf16.count, length: 0)
        if Range(caret, in: updated) != nil { selection = caret }
        sendActions(for: .editingChanged)
        #if ST_GRAPHICS
        NotificationCenter.default.post(name: UITextField.textDidChangeNotification, object: self)
        #endif
    }
}
#if !ST_GRAPHICS
open class UIScrollView: UIView {
    public override init(frame: CGRect = .zero) { super.init(frame:frame); clipsToBounds = true }
    public required init?(coder:NSCoder) { fatalError() }
    public var contentSize = CGSize.zero
    var contentOffset: CGPoint {
        get { bounds.origin }
        set { bounds.origin = newValue }
    }
    func setContentOffset(_ p: CGPoint, animated: Bool) { contentOffset = p }
}

#endif

// Lazily start one FreeType worker, reused across all layouts and time samples.
final class STMetrics {
    let process = Process()
    let input = Pipe(), output = Pipe()
    init() {
        let env = ProcessInfo.processInfo.environment
        process.executableURL = URL(fileURLWithPath:env["ST_PYTHON"]!)
        process.arguments = [env["ST_METRICS"]!]
        process.standardInput = input
        process.standardOutput = output
        try! process.run()
    }
    func measure(_ text: String, _ font: UIFont) -> CGSize {
        let pair = query([text, Double(font.pointSize), font.weight.rawValue])
        return CGSize(width:pair[0],height:pair[1])
    }
    func query(_ value: Any) -> [Double] {
        var request = try! JSONSerialization.data(withJSONObject:value)
        request.append(10)
        input.fileHandleForWriting.write(request)
        var line = Data()
        while true {
            let b = output.fileHandleForReading.availableData
            precondition(!b.isEmpty,"Text and layout worker stopped")
            line.append(b)
            if b.last == 10 { break }
        }
        return try! JSONDecoder().decode([Double].self,from:line)
    }
}
let stMetrics = STMetrics()
private func stMeasure(_ text:String, _ font:UIFont, _ size:CGSize) -> CGSize {
    if text.isEmpty { return .zero }
    let natural = stMetrics.measure(text,font)
    return CGSize(width:min(size.width,natural.width),height:min(size.height,natural.height))
}

var stSamples: [[String:Any]] = []
func stSample(_ name: String, _ view: UIView) {
    view.layoutIfNeeded()
    #if ST_GRAPHICS
    view.layer.layoutIfNeeded()
    STAnimationScheduler.tick()
    #endif
    stSamples.append(["name":name, "tree":view.stNode()])
}
func stSample(_ name: String, _ node: STBackingNode) { stSample(name,node.view) }

public final class UIApplication {
    public enum State { case active, inactive, background }
    public static let shared = UIApplication()
    #if ST_GRAPHICS
    public internal(set) weak var keyWindow:UIWindow?
    public var windows:[UIWindow] { keyWindow.map { [$0] } ?? [] }
    public var connectedScenes:Set<UIScene> { Set(windows.compactMap { $0.windowScene }) }
    public var statusBarOrientation:UIInterfaceOrientation { keyWindow?.windowScene?.interfaceOrientation ?? .portrait }
    public var statusBarFrame:CGRect { CGRect(x:0,y:0,width:UIScreen.main.bounds.width,height:keyWindow?.safeAreaInsets.top ?? 0) }
    #endif
    public static let willEnterForegroundNotification = Notification.Name("UIApplicationWillEnterForegroundNotification")
    public static let didEnterBackgroundNotification = Notification.Name("UIApplicationDidEnterBackgroundNotification")
    public var applicationState: State = .active {
        didSet {
            if (oldValue == .background) != (applicationState == .background) {
                NotificationCenter.default.post(name: applicationState == .background ? Self.didEnterBackgroundNotification : Self.willEnterForegroundNotification, object: self)
            }
        }
    }
}

public struct CAFrameRateRange: Equatable {
    public var minimum, maximum, preferred: Float
    public static let `default` = CAFrameRateRange(minimum: 0, maximum: 0)
    public init(minimum: Float, maximum: Float, preferred: Float = 0) {
        self.minimum = minimum
        self.maximum = maximum
        self.preferred = preferred
    }
}

// Frame time belongs to the reviewed host. No wall-clock drift during slow renders.
public enum STClock {
    fileprivate static var links: [CADisplayLink] = []
    public private(set) static var frame = 0
    public static func advance() {
        frame += 1
        STFeedback.advance(to: Double(frame) / 60)
        #if ST_SEPARATE_MODULES
        stAdvanceTimers()
        #endif
        for link in links { link.fire() }
        #if ST_GRAPHICS
        STAnimationScheduler.tick()
        #endif
    }
}

public func CACurrentMediaTime() -> Double { 1 + Double(STClock.frame) / 60 }

public final class CADisplayLink {
    private var handler: ((CADisplayLink) -> Void)?
    public var preferredFrameRateRange = CAFrameRateRange.default
    public var preferredFramesPerSecond = 0
    public var isPaused = false
    public private(set) var timestamp = 0.0
    public private(set) var targetTimestamp = 0.0
    public let duration = 1.0 / 60
    private var next = 0
    public init(handler: @escaping (CADisplayLink) -> Void) { self.handler = handler }
    public func add(to loop: RunLoop, forMode mode: RunLoop.Mode) {
        if handler != nil && !STClock.links.contains(where: { $0 === self }) {
            STClock.links.append(self)
        }
    }
    public func invalidate() {
        handler = nil
        STClock.links.removeAll { $0 === self }
    }
    fileprivate func fire() {
        guard !isPaused, STClock.frame >= next, let callback = handler else { return }
        let requested = preferredFrameRateRange.preferred > 0 ? preferredFrameRateRange.preferred : preferredFrameRateRange.maximum
        let fps = requested > 0 ? Int(requested) : preferredFramesPerSecond
        let stride = fps > 0 ? max(1, Int((60.0 / Double(fps)).rounded())) : 1
        next = STClock.frame + stride
        timestamp = CACurrentMediaTime()
        targetTimestamp = timestamp + duration * Double(stride)
        callback(self)
    }
}

public class UIFeedbackGenerator {
    private var prepared = false
    public init() {}
    public func prepare() { prepared = true }
    fileprivate func emit(_ kind: String, _ values: [String:Any]) {
        var data = values
        data["prepared"] = prepared
        STFeedback.record(kind,data)
        prepared = false
    }
}
public final class UISelectionFeedbackGenerator: UIFeedbackGenerator {
    public func selectionChanged() { emit("selection",[:]) }
}
public final class UIImpactFeedbackGenerator: UIFeedbackGenerator {
    public enum FeedbackStyle: String { case light, medium, heavy, soft, rigid }
    private let style: FeedbackStyle
    public init(style: FeedbackStyle = .medium) { self.style = style; super.init() }
    public func impactOccurred() { emit("impact",["style":style.rawValue]) }
    public func impactOccurred(intensity: CGFloat) { emit("impact",["style":style.rawValue,"intensity":Double(intensity)]) }
}
public final class UINotificationFeedbackGenerator: UIFeedbackGenerator {
    public enum FeedbackType: String { case success, error, warning }
    public func notificationOccurred(_ type: FeedbackType) { emit("notification",["type":type.rawValue]) }
}
