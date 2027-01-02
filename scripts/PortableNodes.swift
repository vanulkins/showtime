#if ST_SEPARATE_MODULES
@_exported @testable import UIKit
#endif
// View-backed display nodes. Keep logical children and backing views in lockstep.
#if ST_GRAPHICS
public typealias _ASDisplayLayer = CALayer
#endif
open class ASDisplayNode: STBackingNode, Hashable, STAssociated {
    public let stAssociations=STAssociations()
    public static func ==(a:ASDisplayNode,b:ASDisplayNode) -> Bool { a === b }
    public func hash(into hasher:inout Hasher) { hasher.combine(ObjectIdentifier(self)) }
    private var backing: UIView?
    private var make: () -> UIView = { UIView() }
    private var children: [ASDisplayNode] = []
    private(set) weak var supernode: ASDisplayNode?
    var subnodes: [ASDisplayNode]? { children.isEmpty ? nil : children }
    public init() {}
    public init(viewBlock: @escaping () -> UIView) { make = viewBlock }
    #if ST_GRAPHICS
    public var contents: Any? { get { layer.contents } set { layer.contents = newValue } }
    public var contentsScale: CGFloat { get { layer.contentsScale } set { layer.contentsScale = newValue } }
    open var isOpaque = false
    public var hitTestSlop = UIEdgeInsets.zero
    public var displaysAsynchronously=true
    public var isLayerBacked=false
    public var displaySuspended=false
    public var isInHierarchy:Bool { view.superview != nil }
    public var transform:CATransform3D { get { layer.transform } set { layer.transform=newValue } }
    public var sublayerTransform:CATransform3D { get { layer.sublayerTransform } set { layer.sublayerTransform=newValue } }
    public var anchorPoint:CGPoint { get { layer.anchorPoint } set { layer.anchorPoint=newValue } }
    public var zPosition:CGFloat { get { layer.zPosition } set { layer.zPosition=newValue } }
    public var borderWidth:CGFloat { get { layer.borderWidth } set { layer.borderWidth=newValue } }
    public var borderColor:CGColor? { get { layer.borderColor } set { layer.borderColor=newValue } }
    public var shadowColor:CGColor? { get { layer.shadowColor } set { layer.shadowColor=newValue } }
    public var shadowOpacity:Float { get { layer.shadowOpacity } set { layer.shadowOpacity=newValue } }
    public var shadowRadius:CGFloat { get { layer.shadowRadius } set { layer.shadowRadius=newValue } }
    public var shadowOffset:CGSize { get { layer.shadowOffset } set { layer.shadowOffset=newValue } }
    open func didEnterHierarchy() {}
    open func didExitHierarchy() {}
    public func stHierarchy(_ entered:Bool) {
        if entered { didEnterHierarchy() } else { didExitHierarchy() }
        for child in children { child.stHierarchy(entered) }
    }
    open func clearContents() { layer.contents=nil }
    open func recursivelyClearContents() { clearContents(); for child in children { child.recursivelyClearContents() } }
    open func point(inside p:CGPoint,with event:UIEvent?) -> Bool { bounds.inset(by:hitTestSlop).contains(p) }
    open func gestureRecognizerShouldBegin(_ gestureRecognizer:UIGestureRecognizer) -> Bool { true }
    open func touchesBegan(_ touches:Set<UITouch>,with event:UIEvent?) {}
    open func touchesMoved(_ touches:Set<UITouch>,with event:UIEvent?) {}
    open func touchesEnded(_ touches:Set<UITouch>,with event:UIEvent?) {}
    open func touchesCancelled(_ touches:Set<UITouch>?,with event:UIEvent?) {}
    open func accessibilityPerformEscape()->Bool { false }
    public func setLayerBlock(_ make:@escaping () -> CALayer) {
        setViewBlock {
            let v=UIView()
            v.layer=make()
            v.layer.stView=v
            return v
        }
    }
    public convenience init(layerBlock:@escaping () -> CALayer) {
        self.init()
        setLayerBlock(layerBlock)
    }
    public func convert(_ point:CGPoint,to node:ASDisplayNode?) -> CGPoint { view.convert(point,to:node?.view) }
    public func convert(_ point:CGPoint,from node:ASDisplayNode?) -> CGPoint { view.convert(point,from:node?.view) }
    public func convert(_ rect:CGRect,to node:ASDisplayNode?) -> CGRect { view.convert(rect,to:node?.view) }
    public func convert(_ rect:CGRect,from node:ASDisplayNode?) -> CGRect { view.convert(rect,from:node?.view) }
    public var subnodeTransform:CATransform3D { get { layer.sublayerTransform } set { layer.sublayerTransform=newValue } }
    public var isExclusiveTouch:Bool { get { view.isExclusiveTouch } set { view.isExclusiveTouch=newValue } }
    public var tintColor:UIColor? { get { view.tintColor } set { view.tintColor=newValue } }
    private var onLoad:((ASDisplayNode)->Void)?
    public convenience init(viewBlock:@escaping ()->UIView,didLoad:((ASDisplayNode)->Void)?) {
        self.init(viewBlock:viewBlock)
        self.onLoad=didLoad
    }
    public var accessibilityIdentifier:String?
    open var accessibilityElements:[Any]?
    open var accessibilityElementsHidden=false
    public var calculatedSize:CGSize { measuredSize ?? bounds.size }
    private var measuredSize:CGSize?
    @discardableResult public func measure(_ constrainedSize:CGSize)->CGSize {
        let size=calculateSizeThatFits(constrainedSize)
        measuredSize=size
        return size
    }
    public func recursivelyEnsureDisplaySynchronously(_ synchronously:Bool) {
        view.layoutIfNeeded()
        layer.displayIfNeeded()
        for child in children { child.recursivelyEnsureDisplaySynchronously(synchronously) }
    }
    public var isAccessibilityElement = false
    public var accessibilityUsesViewElements=false
    public var isAccessibilityContainer=false
    open func accessibilityScroll(_ direction:UIAccessibilityScrollDirection) -> Bool { false }
    public var accessibilityLabel: String?
    public var accessibilityHint: String?
    public var accessibilityValue: String?
    open var accessibilityTraits: UIAccessibilityTraits = []
    open func accessibilityActivate() -> Bool { false }
    open func accessibilityIncrement() {}
    open func accessibilityDecrement() {}
    open func accessibilityElementDidBecomeFocused() {}
    public func setViewBlock(_ factory:@escaping () -> UIView) {
        precondition(backing?.superview == nil && children.isEmpty)
        let previous = backing
        make = {
            let new = factory()
            if let previous {
                new.frame = previous.frame
                new.backgroundColor = previous.backgroundColor
                new.alpha = previous.alpha
                new.isHidden = previous.isHidden
            }
            return new
        }
        backing = nil
    }
    open func drawParameters(forAsyncLayer layer: _ASDisplayLayer) -> NSObjectProtocol? { nil }
    open class func draw(_ bounds: CGRect, withParameters parameters: Any?, isCancelled: () -> Bool, isRasterizing: Bool) {}
    public func stDraw(_ bounds:CGRect) {
        guard !displaySuspended else { return }
        let parameters = drawParameters(forAsyncLayer:layer)
        type(of:self).draw(bounds,withParameters:parameters,isCancelled:{ false },isRasterizing:false)
    }
    public func setNeedsDisplay() { view.setNeedsDisplay() }
    #endif
    private var stRequestedContentMode: UIView.ContentMode?
    public var contentMode: UIView.ContentMode {
        get { backing?.contentMode ?? stRequestedContentMode ?? .scaleToFill }
        set {
            stRequestedContentMode = newValue
            backing?.contentMode = newValue
        }
    }
    var isNodeLoaded: Bool { backing != nil }
    open var view: UIView {
        if let v = backing { return v }
        let v = make()
        if let mode = stRequestedContentMode { v.contentMode = mode }
        backing = v
        v.stOwner = self
        didLoad()
        #if ST_GRAPHICS
        onLoad?(self)
        onLoad=nil
        #endif
        return v
    }
    var frame: CGRect { get { view.frame } set { view.frame = newValue } }
    var bounds: CGRect { get { view.bounds } set { view.bounds = newValue } }
    var position: CGPoint { get { view.center } set { view.center = newValue } }
    var backgroundColor: UIColor? { get { view.backgroundColor } set { view.backgroundColor = newValue } }
    var alpha: CGFloat { get { view.alpha } set { view.alpha = newValue } }
    var isHidden: Bool { get { view.isHidden } set { view.isHidden = newValue } }
    var clipsToBounds: Bool { get { view.clipsToBounds } set { view.clipsToBounds = newValue } }
    var isUserInteractionEnabled: Bool { get { view.isUserInteractionEnabled } set { view.isUserInteractionEnabled = newValue } }
    var layer: CALayer { view.layer }
    var cornerRadius: CGFloat { get { layer.cornerRadius } set { layer.cornerRadius = newValue } }
    open func didLoad() {}
    open func layout() {}
    open func calculateSizeThatFits(_ constrainedSize: CGSize) -> CGSize { view.sizeThatFits(constrainedSize) }
    open func hitTest(_ point: CGPoint, with event: UIEvent?) -> UIView? { view.stHit(point,event) }
    public func addSubnode(_ node: ASDisplayNode) {
        node.removeFromSupernode()
        insertSubnode(node, at:UInt(children.count))
    }
    public func insertSubnode(_ node: ASDisplayNode, at index: UInt) {
        var ancestor: ASDisplayNode? = self
        while let a = ancestor { precondition(a !== node); ancestor = a.supernode }
        node.removeFromSupernode()
        children.insert(node,at:Int(index))
        node.supernode = self
        view.insertSubview(node.view,at:Int(index))
    }
    public func insertSubnode(_ node:ASDisplayNode,belowSubnode sibling:ASDisplayNode) {
        node.removeFromSupernode()
        guard let i=children.firstIndex(where:{ $0 === sibling }) else { return }
        insertSubnode(node,at:UInt(i))
    }
    public func insertSubnode(_ node:ASDisplayNode,aboveSubnode sibling:ASDisplayNode) {
        node.removeFromSupernode()
        guard let i=children.firstIndex(where:{ $0 === sibling }) else { return }
        insertSubnode(node,at:UInt(i+1))
    }
    public func replaceSubnode(_ old:ASDisplayNode,with new:ASDisplayNode) {
        guard let i=children.firstIndex(where:{ $0 === old }) else { return }
        old.removeFromSupernode()
        insertSubnode(new,at:UInt(i))
    }
    public func removeFromSupernode() {
        supernode?.children.removeAll { $0 === self }
        supernode = nil
        backing?.removeFromSuperview()
    }
    public func invalidateCalculatedLayout() {
        #if ST_GRAPHICS
        measuredSize=nil
        #endif
        setNeedsLayout()
    }
    public func setNeedsLayout() { view.setNeedsLayout() }
    func layoutIfNeeded() { view.layoutIfNeeded() }
}
#if !ST_NO_ASIMAGENODE
class ASImageNode: ASDisplayNode {
    override init() { super.init(viewBlock: { UIImageView() }) }
    var image: UIImage? {
        get { (view as! UIImageView).image }
        set { (view as! UIImageView).image = newValue }
    }
}
#endif
open class ASScrollNode: ASDisplayNode {
    public override init() { super.init(viewBlock: { UIScrollView() }) }
    public override var view:UIScrollView { super.view as! UIScrollView }
    public var scrollView: UIScrollView { view }
    #if ST_GRAPHICS
    public var canCancelAllTouchesInViews:Bool {
        get { view.canCancelContentTouches }
        set { view.canCancelContentTouches=newValue }
    }
    #endif
}

public extension UIView {
    var asyncdisplaykit_node:ASDisplayNode? { stOwner as? ASDisplayNode }
    func addSubnode(_ node: ASDisplayNode) {
        node.removeFromSupernode()
        addSubview(node.view)
    }
}

#if ST_GRAPHICS
public final class ASCGImageBuffer {
    private var storage: UnsafeMutableRawPointer?
    public let length: UInt
    public init?(length:UInt) {
        guard length > 0, length <= 128*1024*1024, let data = calloc(1,Int(length)) else { return nil }
        self.length = length
        storage = data
    }
    public var mutableBytes: UnsafeMutableRawPointer {
        guard let storage else { preconditionFailure("Image memory has already been transferred to the data provider") }
        return storage
    }
    public func createDataProviderAndInvalidate() -> CGDataProvider {
        let data = mutableBytes
        let result = CGDataProvider(dataInfo:data,data:data,size:Int(length)) { info,_,_ in free(info) }!
        storage = nil
        return result
    }
    deinit { free(storage) }
}
public func ASDisplayNodeSetResizableContents(_ layer:CALayer,_ image:UIImage?) {
    layer.contents = image?.cgImage
    guard let image, image.size.width > 0, image.size.height > 0 else { return }
    let edges = image.capInsets, size = image.size
    layer.contentsScale = image.scale
    layer.contentsCenter = CGRect(x:edges.left/size.width,y:edges.top/size.height,
        width:max(0,size.width-edges.left-edges.right)/size.width,
        height:max(0,size.height-edges.top-edges.bottom)/size.height)
}
#endif

#if ST_GRAPHICS
public func ASIsCGPositionValidForLayout(_ value:CGPoint)->Bool { value.x.isFinite && value.y.isFinite }
public func ASIsCGRectValidForLayout(_ value:CGRect)->Bool {
    ASIsCGPositionValidForLayout(value.origin) && value.size.width.isFinite && value.size.height.isFinite && value.size.width>=0 && value.size.height>=0
}
public func ASPerformMainThreadDeallocation(_ reference:inout AnyObject?) {
    if Thread.isMainThread { reference=nil; return }
    let item=reference
    reference=nil
    DispatchQueue.main.async { withExtendedLifetime(item) {} }
}
public func ASDisplayNodeCachedAccessibilityElements(_ root:ASDisplayNode?) -> [Any]? {
    guard let root,!root.accessibilityElementsHidden,!root.accessibilityUsesViewElements else { return nil }
    if let explicit=root.accessibilityElements { return explicit }
    var collected=[Any]()
    for node in root.subnodes ?? [] where !node.accessibilityElementsHidden && !node.isHidden && node.alpha>0 {
        if node.isAccessibilityElement { collected.append(node) }
        else { collected.append(contentsOf:ASDisplayNodeCachedAccessibilityElements(node) ?? []) }
    }
    return collected
}
#endif
