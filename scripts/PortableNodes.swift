#if ST_SEPARATE_MODULES
@_exported @testable import UIKit
#endif
// View-backed display nodes. Keep logical children and backing views in lockstep.
#if ST_GRAPHICS
public typealias _ASDisplayLayer = CALayer
#endif
open class ASDisplayNode: STBackingNode {
    private var backing: UIView?
    private var make: () -> UIView = { UIView() }
    private var children: [ASDisplayNode] = []
    private(set) weak var supernode: ASDisplayNode?
    var subnodes: [ASDisplayNode]? { children.isEmpty ? nil : children }
    public init() {}
    init(viewBlock: @escaping () -> UIView) { make = viewBlock }
    #if ST_GRAPHICS
    public var contents: Any? { get { layer.contents } set { layer.contents = newValue } }
    public var contentsScale: CGFloat { get { layer.contentsScale } set { layer.contentsScale = newValue } }
    public var isOpaque = false
    public var isAccessibilityElement = false
    public var accessibilityLabel: String?
    public var accessibilityHint: String?
    public var accessibilityValue: String?
    public var accessibilityTraits: UIAccessibilityTraits = []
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
        let parameters = drawParameters(forAsyncLayer:layer)
        type(of:self).draw(bounds,withParameters:parameters,isCancelled:{ false },isRasterizing:false)
    }
    public func setNeedsDisplay() { view.setNeedsDisplay() }
    #endif
    var isNodeLoaded: Bool { backing != nil }
    public var view: UIView {
        if let v = backing { return v }
        let v = make()
        backing = v
        v.stOwner = self
        didLoad()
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
    func addSubnode(_ node: ASDisplayNode) {
        node.removeFromSupernode()
        insertSubnode(node, at:UInt(children.count))
    }
    func insertSubnode(_ node: ASDisplayNode, at index: UInt) {
        var ancestor: ASDisplayNode? = self
        while let a = ancestor { precondition(a !== node); ancestor = a.supernode }
        node.removeFromSupernode()
        children.insert(node,at:Int(index))
        node.supernode = self
        view.insertSubview(node.view,at:Int(index))
    }
    func removeFromSupernode() {
        supernode?.children.removeAll { $0 === self }
        supernode = nil
        backing?.removeFromSuperview()
    }
    public func invalidateCalculatedLayout() { setNeedsLayout() }
    public func setNeedsLayout() { view.setNeedsLayout() }
    func layoutIfNeeded() { view.layoutIfNeeded() }
}
class ASImageNode: ASDisplayNode {
    override init() { super.init(viewBlock: { UIImageView() }) }
    var image: UIImage? {
        get { (view as! UIImageView).image }
        set { (view as! UIImageView).image = newValue }
    }
}
class ASScrollNode: ASDisplayNode {
    override init() { super.init(viewBlock: { UIScrollView() }) }
    var scrollView: UIScrollView { view as! UIScrollView }
}

public extension UIView {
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
