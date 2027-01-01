import Foundation

public struct UILayoutPriority: RawRepresentable, Comparable {
    public let rawValue: Float
    public init(rawValue: Float) { self.rawValue = rawValue }
    public init(_ value: Float) { self.init(rawValue: value) }
    public static let required = Self(1000)
    public static let defaultHigh = Self(750)
    public static let defaultLow = Self(250)
    public static let fittingSizeLevel = Self(50)
    public static func < (lhs: Self, rhs: Self) -> Bool { lhs.rawValue < rhs.rawValue }
}

public final class NSLayoutConstraint: NSObject {
    public enum Axis: Int { case horizontal, vertical }
    public enum Relation: String { case equal, lessThanOrEqual, greaterThanOrEqual }
    public enum Attribute: String {
        case left, right, top, bottom, leading, trailing, width, height, centerX, centerY, notAnAttribute
    }
    public private(set) weak var firstItem: AnyObject?
    public private(set) weak var secondItem: AnyObject?
    public let firstAttribute: Attribute
    public let secondAttribute: Attribute
    public let relation: Relation
    public let multiplier: CGFloat
    public var constant: CGFloat
    public var priority: UILayoutPriority = .required
    public var identifier: String?
    public init(item: AnyObject, attribute: Attribute, relatedBy: Relation, toItem: AnyObject?,
                attribute second: Attribute, multiplier: CGFloat, constant: CGFloat) {
        firstItem = item
        secondItem = toItem
        firstAttribute = attribute
        secondAttribute = second
        relation = relatedBy
        self.multiplier = multiplier
        self.constant = constant
    }
    static func view(_ item: AnyObject?) -> UIView? {
        (item as? UIView) ?? (item as? UILayoutGuide)?.owningView
    }
    public var isActive = false {
        didSet {
            guard isActive != oldValue, let owner = Self.view(firstItem) else { return }
            if isActive { owner.stConstraints.append(self) }
            else { owner.stConstraints.removeAll { $0 === self } }
            owner.setNeedsLayout()
        }
    }
    public static func activate(_ constraints: [NSLayoutConstraint]) {
        for c in constraints { c.isActive = true }
    }
    public static func deactivate(_ constraints: [NSLayoutConstraint]) {
        for c in constraints { c.isActive = false }
    }
}

public final class UILayoutGuide: NSObject {
    public private(set) weak var owningView: UIView?
    init(_ view: UIView) { owningView = view }
    public var layoutFrame: CGRect {
        guard let view = owningView else { return .zero }
        return view.bounds.inset(by: view.safeAreaInsets)
    }
}

public class NSLayoutAnchor<Axis>: NSObject {
    fileprivate weak var item: AnyObject?
    fileprivate let attr: NSLayoutConstraint.Attribute
    fileprivate init(_ item: AnyObject, _ attr: NSLayoutConstraint.Attribute) {
        self.item = item
        self.attr = attr
    }
    fileprivate func link(_ other: NSLayoutAnchor<Axis>?, _ relation: NSLayoutConstraint.Relation,
                          _ factor: CGFloat, _ value: CGFloat) -> NSLayoutConstraint {
        NSLayoutConstraint(item: item!, attribute: attr, relatedBy: relation, toItem: other?.item,
                           attribute: other?.attr ?? .notAnAttribute, multiplier: factor, constant: value)
    }
    public func constraint(equalTo anchor: NSLayoutAnchor<Axis>, constant c: CGFloat = 0) -> NSLayoutConstraint {
        link(anchor, .equal, 1, c)
    }
    public func constraint(lessThanOrEqualTo anchor: NSLayoutAnchor<Axis>, constant c: CGFloat = 0) -> NSLayoutConstraint {
        link(anchor, .lessThanOrEqual, 1, c)
    }
    public func constraint(greaterThanOrEqualTo anchor: NSLayoutAnchor<Axis>, constant c: CGFloat = 0) -> NSLayoutConstraint {
        link(anchor, .greaterThanOrEqual, 1, c)
    }
}
public final class NSLayoutXAxisAnchor: NSLayoutAnchor<NSLayoutXAxisAnchor> {}
public final class NSLayoutYAxisAnchor: NSLayoutAnchor<NSLayoutYAxisAnchor> {}
public final class NSLayoutDimension: NSLayoutAnchor<NSLayoutDimension> {
    public func constraint(equalToConstant c: CGFloat) -> NSLayoutConstraint { link(nil,.equal,1,c) }
    public func constraint(lessThanOrEqualToConstant c: CGFloat) -> NSLayoutConstraint { link(nil,.lessThanOrEqual,1,c) }
    public func constraint(greaterThanOrEqualToConstant c: CGFloat) -> NSLayoutConstraint { link(nil,.greaterThanOrEqual,1,c) }
    public func constraint(equalTo a: NSLayoutDimension, multiplier m: CGFloat, constant c: CGFloat = 0) -> NSLayoutConstraint {
        link(a,.equal,m,c)
    }
    public func constraint(lessThanOrEqualTo a: NSLayoutDimension, multiplier m: CGFloat, constant c: CGFloat = 0) -> NSLayoutConstraint {
        link(a,.lessThanOrEqual,m,c)
    }
    public func constraint(greaterThanOrEqualTo a: NSLayoutDimension, multiplier m: CGFloat, constant c: CGFloat = 0) -> NSLayoutConstraint {
        link(a,.greaterThanOrEqual,m,c)
    }
}

public protocol STLayoutItem: AnyObject {}
extension UILayoutGuide: STLayoutItem {}
extension UIView: STLayoutItem {}
public extension STLayoutItem {
    var leadingAnchor: NSLayoutXAxisAnchor { .init(self,.leading) }
    var trailingAnchor: NSLayoutXAxisAnchor { .init(self,.trailing) }
    var leftAnchor: NSLayoutXAxisAnchor { .init(self,.left) }
    var rightAnchor: NSLayoutXAxisAnchor { .init(self,.right) }
    var topAnchor: NSLayoutYAxisAnchor { .init(self,.top) }
    var bottomAnchor: NSLayoutYAxisAnchor { .init(self,.bottom) }
    var centerXAnchor: NSLayoutXAxisAnchor { .init(self,.centerX) }
    var centerYAnchor: NSLayoutYAxisAnchor { .init(self,.centerY) }
    var widthAnchor: NSLayoutDimension { .init(self,.width) }
    var heightAnchor: NSLayoutDimension { .init(self,.height) }
}
public extension UIView {
    static var noIntrinsicMetric: CGFloat { -1 }
    var constraints: [NSLayoutConstraint] { stConstraints }
    func addConstraint(_ c: NSLayoutConstraint) { c.isActive = true }
    func removeConstraint(_ c: NSLayoutConstraint) { c.isActive = false }
    func addConstraints(_ cs: [NSLayoutConstraint]) { NSLayoutConstraint.activate(cs) }
    func removeConstraints(_ cs: [NSLayoutConstraint]) { NSLayoutConstraint.deactivate(cs) }
    func setContentHuggingPriority(_ p: UILayoutPriority, for axis: NSLayoutConstraint.Axis) {
        stHugging[axis.rawValue] = p.rawValue
    }
    func setContentCompressionResistancePriority(_ p: UILayoutPriority, for axis: NSLayoutConstraint.Axis) {
        stResistance[axis.rawValue] = p.rawValue
    }
}

func stSolveConstraints(_ root: UIView) {
    var views = [root]
    var rules = [NSLayoutConstraint]()
    var index = 0
    while index < views.count {
        let v = views[index]
        views.append(contentsOf:v.subviews)
        rules.append(contentsOf:v.stConstraints)
        index += 1
    }
    if rules.isEmpty { return }
    let ids = Dictionary(uniqueKeysWithValues: views.enumerated().map { (ObjectIdentifier($0.element),$0.offset) })
    func id(_ v: UIView?) -> Int { v.flatMap { ids[ObjectIdentifier($0)] } ?? -1 }
    var equations = [[Any]]()
    for c in rules {
        let a = id(NSLayoutConstraint.view(c.firstItem))
        let b = id(NSLayoutConstraint.view(c.secondItem))
        // Cross-subtree constraints are evaluated on a common ancestor's pass.
        guard a >= 0, b >= 0 || c.secondAttribute == .notAnAttribute else { continue }
        equations.append([a,c.firstAttribute.rawValue,c.firstItem is UILayoutGuide,c.relation.rawValue,
                          b,c.secondAttribute.rawValue,c.secondItem is UILayoutGuide,c.multiplier,c.constant,c.priority.rawValue])
    }
    if equations.isEmpty { return }
    var rows = [[Any]]()
    for v in views {
        let f = v === root ? v.bounds : v.frame
        let s = v.safeAreaInsets
        let fixed = v === root || v.translatesAutoresizingMaskIntoConstraints
        let natural = fixed ? CGSize.zero : v.intrinsicContentSize
        rows.append([id(v.superview),f.minX,f.minY,f.width,f.height,fixed,0,
                     s.top,s.left,s.bottom,s.right,natural.width,natural.height,
                     v.stHugging[0],v.stHugging[1],v.stResistance[0],v.stResistance[1]])
    }
    let values = stMetrics.query(["views":rows,"rules":equations])
    for (i,v) in views.enumerated() where i > 0 && !v.translatesAutoresizingMaskIntoConstraints {
        let n = 4*i
        let next = CGRect(x:values[n],y:values[n+1],width:values[n+2],height:values[n+3])
        if v.frame != next { v.frame = next }
    }
}
