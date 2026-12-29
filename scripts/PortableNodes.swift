#if ST_SEPARATE_MODULES
@_exported @testable import UIKit
#endif
// View-backed display nodes. Keep logical children and backing views in lockstep.
open class ASDisplayNode: STBackingNode {
    private var backing: UIView?
    private var make: () -> UIView = { UIView() }
    private var children: [ASDisplayNode] = []
    private(set) weak var supernode: ASDisplayNode?
    var subnodes: [ASDisplayNode]? { children.isEmpty ? nil : children }
    public init() {}
    init(viewBlock: @escaping () -> UIView) { make = viewBlock }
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
    func setNeedsLayout() { view.setNeedsLayout() }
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
