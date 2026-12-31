import Foundation
import CoreGraphics
import ObjectiveC

public let kCAOnOrderIn = "onOrderIn"
public let kCAOnOrderOut = "onOrderOut"
public let kCATransition = "transition"
public enum CALayerCornerCurve:String { case circular,continuous }
public enum CALayerContentsGravity:String {
    case center,top,bottom,left,right,topLeft,topRight,bottomLeft,bottomRight,resize,resizeAspect,resizeAspectFill
}
public enum CALayerContentsFilter:String { case linear,nearest,trilinear }
public enum CALayerContentsFormat:String { case RGBA8Uint,RGBA16Float,gray8Uint }
public struct CACornerMask:OptionSet {
    public let rawValue:UInt
    public init(rawValue:UInt) { self.rawValue=rawValue }
    public static let layerMinXMinYCorner = Self(rawValue:1)
    public static let layerMaxXMinYCorner = Self(rawValue:2)
    public static let layerMinXMaxYCorner = Self(rawValue:4)
    public static let layerMaxXMaxYCorner = Self(rawValue:8)
}
public protocol CALayerDelegate:AnyObject {
    func display(_ layer:CALayer)
    func draw(_ layer:CALayer,in context:CGContext)
    func layoutSublayers(of layer:CALayer)
    func action(for layer:CALayer,forKey event:String) -> CAAction?
}
public extension CALayerDelegate {
    func display(_ layer:CALayer) {}
    func draw(_ layer:CALayer,in context:CGContext) {}
    func layoutSublayers(of layer:CALayer) {}
    func action(for layer:CALayer,forKey event:String) -> CAAction? { nil }
}

final class STLayerEntry {
    weak var owner:CALayer?
    let key:String
    let animation:CAAnimation
    let begin:Double
    var started=false, stopped=false
    var completions=[() -> Void]()
    init(owner:CALayer,key:String,animation:CAAnimation) {
        self.owner=owner; self.key=key; self.animation=animation
        begin=animation.beginTime != 0 ? animation.beginTime : owner.localTime
    }
    func step() {
        guard let owner, !stopped else { return }
        let t=(owner.localTime-begin)*Double(animation.speed)+animation.timeOffset
        guard t >= -1e-10 else { return }
        if !started {
            started=true
            animation.delegate?.animationDidStart(animation)
        }
        if t >= animation.activeDuration-1e-8 && !stopped {
            if animation.isRemovedOnCompletion { owner.detach(self) }
            stop(true)
        }
    }
    func stop(_ finished:Bool) {
        guard !stopped else { return }
        stopped=true
        animation.delegate?.animationDidStop(animation,finished:finished)
        let callbacks=completions
        completions.removeAll()
        for callback in callbacks { callback() }
    }
}
enum STAnimationScheduler {
    final class WeakEntry {
        weak var entry:STLayerEntry?
        init(_ value:STLayerEntry) { entry=value }
    }
    static var active=[WeakEntry]()
    static var sequence=0
    static func register(_ entry:STLayerEntry) {
        active.append(WeakEntry(entry))
        CATransaction.track(entry)
    }
    static func tick() {
        let pending=active
        for item in pending { item.entry?.step() }
        active.removeAll { $0.entry?.stopped != false }
    }
}

public enum CATransaction {
    private final class Group {
        var disabled=false
        var duration=0.25
        var timing:CAMediaTimingFunction?
        var completion:(() -> Void)?
        var entries=[STAnimationScheduler.WeakEntry]()
    }
    private static var stack=[Group()]
    private static var current:Group { stack.last! }
    public static func begin() {
        let g=Group()
        g.disabled=current.disabled; g.duration=current.duration; g.timing=current.timing
        stack.append(g)
    }
    public static func setDisableActions(_ value:Bool) { current.disabled=value }
    public static func disableActions() -> Bool { current.disabled }
    public static func setAnimationDuration(_ duration:Double) { current.duration=duration }
    public static func animationDuration() -> Double { current.duration }
    public static func setAnimationTimingFunction(_ value:CAMediaTimingFunction?) { current.timing=value }
    public static func animationTimingFunction() -> CAMediaTimingFunction? { current.timing }
    public static func setCompletionBlock(_ block:(() -> Void)?) { current.completion=block }
    public static func completionBlock() -> (() -> Void)? { current.completion }
    static func track(_ e:STLayerEntry) {
        for group in stack where group !== stack[0] || group.completion != nil {
            group.entries.append(STAnimationScheduler.WeakEntry(e))
        }
    }
    public static func commit() {
        let g=current
        if stack.count > 1 { stack.removeLast() } else { stack[0]=Group() }
        guard let block=g.completion else { return }
        let pending=g.entries.compactMap { $0.entry }.filter { !$0.stopped }
        var remaining=pending.count
        if remaining == 0 { block() }
        for item in pending {
            item.completions.append { remaining -= 1; if remaining == 0 { block() } }
        }
    }
    public static func flush() {
        if stack.count == 1 { commit() }
        STAnimationScheduler.tick()
    }
}

open class CALayer:NSObject, STAssociated {
    public let stAssociations=STAssociations()
    public weak var delegate:CALayerDelegate?
    weak var stView:UIView?
    #if ST_OBJC
    var nativeLayer:STObject?
    #endif
    open var bounds=CGRect.zero { willSet { STViewAnimations.capture(self,"bounds") } }
    open var position=CGPoint.zero { willSet { STViewAnimations.capture(self,"position") } }
    open var anchorPoint=CGPoint(x:0.5,y:0.5)
    open var zPosition:CGFloat=0
    open var anchorPointZ:CGFloat=0
    open var transform=CATransform3DIdentity { willSet { STViewAnimations.capture(self,"transform") } }
    open var sublayerTransform=CATransform3DIdentity
    open var frame:CGRect {
        get {
            CGRect(x:position.x-bounds.width*anchorPoint.x,y:position.y-bounds.height*anchorPoint.y,
                   width:bounds.width,height:bounds.height)
        }
        set {
            bounds.size=newValue.size
            position=CGPoint(x:newValue.origin.x+newValue.width*anchorPoint.x,
                             y:newValue.origin.y+newValue.height*anchorPoint.y)
        }
    }
    open func affineTransform() -> CGAffineTransform { CATransform3DGetAffineTransform(transform) }
    open func setAffineTransform(_ t:CGAffineTransform) { transform=CATransform3DMakeAffineTransform(t) }
    public var name:String?
    open var contents:Any?
    open var contentsScale:CGFloat=1
    open var contentsGravity:CALayerContentsGravity = .resize
    open var contentsFormat:CALayerContentsFormat = .RGBA8Uint
    open var contentsCenter=CGRect(x:0,y:0,width:1,height:1)
    open var contentsRect=CGRect(x:0,y:0,width:1,height:1)
    open var minificationFilter:CALayerContentsFilter = .linear
    open var magnificationFilter:CALayerContentsFilter = .linear
    open var isOpaque=false
    open var isHidden=false
    open var opacity:Float=1 { willSet { STViewAnimations.capture(self,"opacity") } }
    open var masksToBounds=false
    open var stLayerTintColor:CGColor?
    open var borderColor:CGColor? { willSet { STViewAnimations.capture(self,"borderColor") } }
    open var backgroundColor:CGColor? { willSet { STViewAnimations.capture(self,"backgroundColor") } }
    open var borderWidth:CGFloat=0 { willSet { STViewAnimations.capture(self,"borderWidth") } }
    open var cornerRadius:CGFloat=0 { willSet { STViewAnimations.capture(self,"cornerRadius") } }
    open var cornerCurve:CALayerCornerCurve = .circular
    open var maskedCorners=CACornerMask(rawValue:15)
    open var shadowColor:CGColor?=CGColor(gray:0,alpha:1)
    open var shadowOpacity:Float=0
    open var shadowOffset=CGSize(width:0,height: -3)
    open var shadowRadius:CGFloat=3
    open var shadowPath:CGPath?
    open var mask:CALayer?
    open var shouldRasterize=false
    open var rasterizationScale:CGFloat=1
    open var allowsGroupOpacity=true
    open var allowsEdgeAntialiasing=false
    open var isDoubleSided=true
    open var drawsAsynchronously=false
    open var needsDisplayOnBoundsChange=false
    open var actions:[String:CAAction]?
    open var filters:[Any]?
    open var compositingFilter:Any?
    open var backgroundFilters:[Any]?
    open var speed:Float=1
    open var timeOffset:Double=0
    open var beginTime:Double=0
    public private(set) weak var superlayer:CALayer?
    var children=[CALayer]()
    var entries=[STLayerEntry]()
    var customValues=[String:Any]()
    private var dirtyLayout=true, dirtyDisplay=false
    open var sublayers:[CALayer]? {
        get { children.isEmpty ? nil : children }
        set {
            for layer in children { layer.removeFromSuperlayer() }
            for layer in newValue ?? [] { addSublayer(layer) }
        }
    }
    public override init() { super.init() }
    public required init?(coder:NSCoder) { return nil }
    public init(layer:Any) {
        super.init()
        guard let a=layer as? CALayer else { return }
        bounds=a.bounds; position=a.position; anchorPoint=a.anchorPoint; anchorPointZ=a.anchorPointZ
        zPosition=a.zPosition; transform=a.transform; sublayerTransform=a.sublayerTransform
        opacity=a.opacity; isHidden=a.isHidden; isOpaque=a.isOpaque; masksToBounds=a.masksToBounds
        backgroundColor=a.backgroundColor; borderColor=a.borderColor; borderWidth=a.borderWidth
        cornerRadius=a.cornerRadius; cornerCurve=a.cornerCurve; maskedCorners=a.maskedCorners
        contents=a.contents; contentsScale=a.contentsScale; contentsCenter=a.contentsCenter
        contentsRect=a.contentsRect; contentsGravity=a.contentsGravity; stLayerTintColor=a.stLayerTintColor
        shadowOpacity=a.shadowOpacity; shadowOffset=a.shadowOffset; shadowRadius=a.shadowRadius
        shadowColor=a.shadowColor; shadowPath=a.shadowPath; mask=a.mask; customValues=a.customValues
        children=a.children; speed=a.speed; beginTime=a.beginTime; timeOffset=a.timeOffset
    }
    public class func instancesRespond(to selector:Selector) -> Bool {
        ["setCornerRadius:","setCornerCurve:","setBounds:","setPosition:","setTransform:","setContents:","setOpacity:","setMask:"].contains(selector.name)
    }
    open func action(forKey event:String) -> CAAction? {
        delegate?.action(for:self,forKey:event) ?? actions?[event]
    }
    open func addSublayer(_ layer:CALayer) { insertSublayer(layer,at:UInt32(children.count)) }
    open func insertSublayer(_ layer:CALayer,at index:UInt32) {
        var parent:CALayer?=self
        while let check=parent {
            precondition(check !== layer,"Cyclic CALayer hierarchy")
            parent=check.superlayer
        }
        layer.removeFromSuperlayer()
        layer.superlayer=self
        children.insert(layer,at:min(Int(index),children.count))
        layer.action(forKey:kCAOnOrderIn)?.run(forKey:kCAOnOrderIn,object:layer,arguments:nil)
        setNeedsLayout()
    }
    open func insertSublayer(_ layer:CALayer,above other:CALayer?) {
        let index=children.firstIndex { $0 === other }.map { $0+1 } ?? children.count
        insertSublayer(layer,at:UInt32(index))
    }
    open func insertSublayer(_ layer:CALayer,below other:CALayer?) {
        insertSublayer(layer,at:UInt32(children.firstIndex { $0 === other } ?? 0))
    }
    open func replaceSublayer(_ old:CALayer,with new:CALayer) {
        guard let i=children.firstIndex(where:{ $0 === old }) else { return }
        old.removeFromSuperlayer()
        insertSublayer(new,at:UInt32(i))
    }
    open func removeFromSuperlayer() {
        if let parent=superlayer {
            parent.children.removeAll { $0 === self }
            superlayer=nil
            action(forKey:kCAOnOrderOut)?.run(forKey:kCAOnOrderOut,object:self,arguments:nil)
            parent.setNeedsLayout()
        }
    }
    open func setNeedsLayout() { dirtyLayout=true }
    open func needsLayout() -> Bool { dirtyLayout }
    open func layoutSublayers() { delegate?.layoutSublayers(of:self) }
    open func layoutIfNeeded() {
        if dirtyLayout { dirtyLayout=false; layoutSublayers() }
        for child in children { child.layoutIfNeeded() }
    }
    open func needsDisplay() -> Bool { dirtyDisplay }
    open func setNeedsDisplay() { dirtyDisplay=true }
    open func setNeedsDisplay(_ rect:CGRect) { dirtyDisplay=true }
    open func display() { delegate?.display(self) }
    open func displayIfNeeded() { if dirtyDisplay { dirtyDisplay=false; display() } }
    open func draw(in ctx:CGContext) { delegate?.draw(self,in:ctx) }
    open func contains(_ p:CGPoint) -> Bool { bounds.contains(p) }
    private func local(_ t:Double) -> Double { (t-beginTime)*Double(speed)+timeOffset }
    private func global(_ t:Double) -> Double {
        let p=(t-timeOffset)/Double(speed)+beginTime
        return superlayer?.global(p) ?? p
    }
    private func fromGlobal(_ t:Double) -> Double { local(superlayer?.fromGlobal(t) ?? t) }
    var localTime:Double { fromGlobal(CACurrentMediaTime()) }
    open func convertTime(_ t:Double,from layer:CALayer?) -> Double { fromGlobal(layer?.global(t) ?? t) }
    open func convertTime(_ t:Double,to layer:CALayer?) -> Double { layer?.fromGlobal(global(t)) ?? global(t) }

    open func add(_ animation:CAAnimation,forKey key:String?) {
        let a=animation.copy() as! CAAnimation
        if a.duration == 0 { a.duration=CATransaction.animationDuration() }
        STAnimationScheduler.sequence += 1
        let actualKey=key ?? "st.unnamed.\(STAnimationScheduler.sequence)"
        let previous=entries.first { $0.key == actualKey }
        if let previous { detach(previous) }
        let e=STLayerEntry(owner:self,key:actualKey,animation:a)
        entries.append(e)
        STAnimationScheduler.register(e)
        previous?.stop(false)
    }
    func detach(_ e:STLayerEntry) { entries.removeAll { $0 === e } }
    open func removeAnimation(forKey key:String) {
        if let old=entries.first(where:{ $0.key == key }) { detach(old); old.stop(false) }
    }
    open func removeAllAnimations() {
        let old=entries
        entries.removeAll()
        for e in old { e.stop(false) }
    }
    open func animationKeys() -> [String]? { entries.isEmpty ? nil : entries.map { $0.key } }
    open func animation(forKey key:String) -> CAAnimation? { entries.first { $0.key == key }?.animation }
    open func model() -> Self { self }
    open func presentation() -> Self? {
        guard !entries.isEmpty else { return self }
        return stPresentation() as? Self
    }
    func stPresentation() -> CALayer {
        if entries.isEmpty { return self }
        let out:CALayer
        if let shape=self as? CAShapeLayer { out=CAShapeLayer(layer:shape) }
        else if let gradient=self as? CAGradientLayer { out=CAGradientLayer(layer:gradient) }
        else { out=CALayer(layer:self) }
        for e in entries { out.apply(e.animation,time:localTime-e.begin) }
        return out
    }
    func stNode() -> [String:Any] {
        if let view=stView { return view.stNode() }
        let v=UIView(frame:frame)
        v.layer=self
        return v.stNode()
    }
}

open class CATransformLayer:CALayer {}

public enum CAShapeLayerFillRule:String { case nonZero,evenOdd }
public enum CAShapeLayerLineCap:String { case butt,round,square }
public enum CAShapeLayerLineJoin:String { case miter,round,bevel }
open class CAShapeLayer:CALayer {
    public var path:CGPath?
    public var fillColor:CGColor?=CGColor(gray:0,alpha:1)
    public var strokeColor:CGColor?
    public var fillRule:CAShapeLayerFillRule = .nonZero
    public var lineWidth:CGFloat=1
    public var miterLimit:CGFloat=10
    public var lineCap:CAShapeLayerLineCap = .butt
    public var lineJoin:CAShapeLayerLineJoin = .miter
    public var lineDashPhase:CGFloat=0
    public var lineDashPattern:[NSNumber]?
    public var strokeStart:CGFloat=0
    public var strokeEnd:CGFloat=1
    public override init() { super.init() }
    public required init?(coder:NSCoder) { return nil }
    public override init(layer:Any) {
        super.init(layer:layer)
        guard let a=layer as? CAShapeLayer else { return }
        path=a.path; fillColor=a.fillColor; fillRule=a.fillRule; strokeColor=a.strokeColor
        lineWidth=a.lineWidth; miterLimit=a.miterLimit; lineCap=a.lineCap; lineJoin=a.lineJoin
        lineDashPhase=a.lineDashPhase; lineDashPattern=a.lineDashPattern
        strokeStart=a.strokeStart; strokeEnd=a.strokeEnd
    }
    open override func draw(in ctx:CGContext) {
        guard let path else { return }
        ctx.saveGState()
        defer { ctx.restoreGState() }
        if let fillColor {
            ctx.beginPath(); ctx.addPath(path); ctx.setFillColor(fillColor)
            ctx.fillPath(using:fillRule == .evenOdd ? .evenOdd : .winding)
        }
        if let strokeColor, lineWidth>0, strokeEnd>strokeStart {
            ctx.beginPath()
            ctx.addPath(path)
            if strokeStart>0 || strokeEnd<1 { ctx.stTrimPath(from:strokeStart,to:strokeEnd) }
            ctx.setStrokeColor(strokeColor); ctx.setLineWidth(lineWidth)
            ctx.setMiterLimit(miterLimit)
            ctx.setLineCap(lineCap == .round ? .round : lineCap == .butt ? .butt : .square)
            ctx.setLineJoin(lineJoin == .round ? .round : lineJoin == .miter ? .miter : .bevel)
            if let pattern=lineDashPattern { ctx.setLineDash(phase:lineDashPhase,lengths:pattern.map { CGFloat($0.doubleValue) }) }
            ctx.strokePath()
        }
    }
}

public enum CAGradientLayerType:String { case axial,radial,conic }
open class CAGradientLayer:CALayer {
    public var colors:[Any]?
    public var locations:[NSNumber]?
    public var startPoint=CGPoint(x:0.5,y:0)
    public var endPoint=CGPoint(x:0.5,y:1)
    public var type:CAGradientLayerType = .axial
    public override init() { super.init() }
    public required init?(coder:NSCoder) { return nil }
    public override init(layer:Any) {
        super.init(layer:layer)
        guard let a=layer as? CAGradientLayer else { return }
        colors=a.colors; locations=a.locations; startPoint=a.startPoint; endPoint=a.endPoint; type=a.type
    }
    open override func draw(in ctx:CGContext) {
        guard let colors=colors as? [CGColor], colors.count>=2 else { return }
        let stops=locations?.map { CGFloat($0.doubleValue) } ?? colors.indices.map { CGFloat($0)/CGFloat(colors.count-1) }
        guard stops.count == colors.count,
              let gradient=CGGradient(colorsSpace:nil,colors:colors as NSArray,locations:stops) else { return }
        func p(_ unit:CGPoint)->CGPoint {
            CGPoint(x:bounds.minX+bounds.width*unit.x,y:bounds.minY+bounds.height*unit.y)
        }
        let s=p(startPoint), e=p(endPoint)
        let options:CGGradientDrawingOptions=[.drawsBeforeStartLocation,.drawsAfterEndLocation]
        switch type {
        case .axial: ctx.drawLinearGradient(gradient,start:s,end:e,options:options)
        case .radial: ctx.drawRadialGradient(gradient,startCenter:s,startRadius:0,
                                      endCenter:s,endRadius:hypot(e.x-s.x,e.y-s.y),options:options)
        case .conic: preconditionFailure("Conic gradients require an angular paint source")
        }
    }
}
