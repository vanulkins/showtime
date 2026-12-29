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
    convenience init(rgb: UInt32, alpha: CGFloat = 1) {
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
    func stDraw(_ bounds:CGRect)
    #endif
    func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView?
}
public class UIEvent {}
open class UIView: Hashable, STAssociated {
    public let stAssociations = STAssociations()
    public static func ==(a: UIView,b: UIView) -> Bool { a === b }
    public func hash(into hasher: inout Hasher) { hasher.combine(ObjectIdentifier(self)) }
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
    private func toWindow(_ p: CGPoint) -> CGPoint {
        let local = CGPoint(x:p.x-bounds.midX,y:p.y-bounds.midY).applying(transform)
        let next = CGPoint(x:local.x+center.x,y:local.y+center.y)
        return superview?.toWindow(next) ?? next
    }
    private func fromWindow(_ p: CGPoint) -> CGPoint {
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
    func point(inside p: CGPoint, with event: UIEvent?) -> Bool { bounds.contains(p) }
    func hitTest(_ p: CGPoint, with event: UIEvent?) -> UIView? {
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
    private var gestures: [UIGestureRecognizer] = []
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
    func sizeThatFits(_ size: CGSize) -> CGSize { bounds.size }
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
    var tag = 0
    private(set) var subviews: [UIView] = []
    private(set) weak var superview: UIView?
    public convenience init() { self.init(frame:.zero) }
    public init(frame: CGRect = .zero) {
        #if ST_GRAPHICS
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
        layer.removeFromSuperlayer()
        #endif
        superview?.subviews.removeAll { $0 === self }
        superview = nil
    }
    func insertSubview(_ child: UIView, at index: Int) {
        child.removeFromSuperview()
        child.superview = self
        #if ST_GRAPHICS
        if index < subviews.count { layer.insertSublayer(child.layer,below:subviews[index].layer) }
        else { layer.addSublayer(child.layer) }
        #endif
        subviews.insert(child, at: index)
    }
    func addSubview(_ child: UIView) {
        child.removeFromSuperview()
        insertSubview(child, at: subviews.count)
    }
    open func layoutSubviews() {}
    open var accessibilityElements: [Any]? = nil
    public var isOpaque = false
    public var isAccessibilityElement = false
    public var accessibilityLabel: String?
    public var accessibilityValue: String?
    public var accessibilityHint: String?
    open func draw(_ rect:CGRect) {}
    private var displayGeneration = 0
    public func setNeedsDisplay() { displayGeneration &+= 1 }
    public func setNeedsDisplay(_ rect:CGRect) { setNeedsDisplay() }
    func layoutIfNeeded() {
        stOwner?.layout()
        layoutSubviews()
        for child in subviews { child.layoutIfNeeded() }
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
        if layer.anchorPoint != CGPoint(x:0.5,y:0.5) { node["anchor"]=[layer.anchorPoint.x,layer.anchorPoint.y] }
        let t=layer.transform
        if t.m14 != 0 || t.m24 != 0 || t.m44 != 1 {
            node["projection"]=[t.m11,t.m12,t.m21,t.m22,t.m41,t.m42,t.m14,t.m24,t.m44]
        }
        if let mask=layer.mask { node["mask"]=mask.stNode() }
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
        if let field = self as? UITextField {
            node["text"] = field.text ?? field.placeholder ?? ""
            node["color"] = field.textColor.rgba
            node["fontSize"] = field.font.pointSize
            node["weight"] = field.font.weight.rawValue
            node["alignment"] = field.textAlignment.rawValue
        }
        if let image = self as? UIImageView, let name = image.image?.name, !name.isEmpty {
            node["tint"] = image.tintColor?.rgba
            node["asset"] = name
            node["mode"] = image.contentMode.rawValue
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
public class NSParagraphStyle: NSObject {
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
        stMeasure(text ?? "",font,size)
    }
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
    enum ContentMode: String { case scaleToFill, scaleAspectFit, scaleAspectFill }
    override init(frame: CGRect = .zero) { super.init(frame:frame); isUserInteractionEnabled = false }
    required init?(coder: NSCoder) { fatalError() }
    var contentMode = ContentMode.scaleToFill
    var image: UIImage?
    var tintColor: UIColor?
    convenience init(image: UIImage?) { self.init(frame: .zero); self.image = image }
}

class UIViewController {
    var view = UIView()
    func loadView() {}
    func viewDidLoad() {}
    func viewWillLayoutSubviews() {}
    func viewDidLayoutSubviews() {}
}

func stRender(_ root: Any, width: CGFloat, height: CGFloat) -> [String:Any] {
    if let node = root as? STBackingNode { return stRender(node.view,width:width,height:height) }
    let controller = root as? UIViewController
    controller?.loadView()
    guard let v = controller?.view ?? (root as? UIView) else { fatalError("Expected view or controller") }
    v.frame = CGRect(x: 0, y: 0, width: width, height: height)
    controller?.viewDidLoad()
    controller?.viewWillLayoutSubviews()
    v.layoutIfNeeded()
    controller?.viewDidLayoutSubviews()
    return v.stNode()
}

// Controls dispatch closures synchronously on the Swift driver's thread.
public class UITouch: NSObject {
    fileprivate var windowPoint = CGPoint.zero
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
    public var stHandler: ((UIGestureRecognizer) -> Void)?
    public var state: State = .possible {
        didSet {
            if state == .ended || state == .began || state == .changed { stHandler?(self) }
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
    open func beginTracking(_ touch: UITouch, with event: UIEvent?) -> Bool { isEnabled }
    open func endTracking(_ touch: UITouch?, with event: UIEvent?) {}
    open func cancelTracking(with event: UIEvent?) {}
    open func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) { cancelTracking(with:event) }
    struct Event: OptionSet {
        let rawValue: Int
        static let touchDown = Event(rawValue:1)
        static let touchUpInside = Event(rawValue:64)
        static let valueChanged = Event(rawValue:4096)
        static let editingChanged = Event(rawValue:131072)
        static let primaryActionTriggered = Event(rawValue:8192)
    }
    struct State: OptionSet {
        let rawValue: Int
        static let normal = State([])
        static let highlighted = State(rawValue:1)
        static let disabled = State(rawValue:2)
        static let selected = State(rawValue:4)
    }
    private var handlers: [(Event, () -> Void)] = []
    var isEnabled = true
    var isSelected = false
    var isHighlighted = false
    func addAction(_ action: UIAction, for events: Event) {
        handlers.append((events, { action.invoke() }))
    }
    func sendActions(for events: Event) {
        for (flags, body) in handlers where !flags.intersection(events).isEmpty { body() }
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
class UITextField: UIControl {
    weak var delegate: UITextFieldDelegate?
    var text: String? = ""
    var placeholder: String?
    var font = UIFont.systemFont(ofSize:17)
    var textColor = UIColor.black
    var textAlignment = NSTextAlignment.left
    func insertText(_ value: String) {
        replaceText(NSRange(location: (text ?? "").utf16.count, length:0), value)
    }
    func deleteBackward() {
        guard let current = text, let last = current.last else { return }
        let count = String(last).utf16.count
        replaceText(NSRange(location:current.utf16.count-count,length:count),"")
    }
    private func replaceText(_ range: NSRange, _ value: String) {
        guard isEnabled, delegate?.textField(self,shouldChangeCharactersIn:range,replacementString:value) ?? true else { return }
        text = ((text ?? "") as NSString).replacingCharacters(in:range,with:value)
        sendActions(for:.editingChanged)
    }
}
class UIScrollView: UIView {
    override init(frame: CGRect = .zero) { super.init(frame:frame); clipsToBounds = true }
    required init?(coder:NSCoder) { fatalError() }
    var contentSize = CGSize.zero
    var contentOffset: CGPoint {
        get { bounds.origin }
        set { bounds.origin = newValue }
    }
    func setContentOffset(_ p: CGPoint, animated: Bool) { contentOffset = p }
}

// Lazily start one FreeType worker, reused across all layouts and time samples.
private final class STMetrics {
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
        var request = try! JSONSerialization.data(withJSONObject:[text,Double(font.pointSize),font.weight.rawValue])
        request.append(10)
        input.fileHandleForWriting.write(request)
        var line = Data()
        while true {
            let b = output.fileHandleForReading.readData(ofLength:1)
            precondition(!b.isEmpty,"Text measurement worker stopped")
            if b.first == 10 { break }
            line.append(b)
        }
        let pair = try! JSONDecoder().decode([Double].self,from:line)
        return CGSize(width:pair[0],height:pair[1])
    }
}
private let stMetrics = STMetrics()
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
