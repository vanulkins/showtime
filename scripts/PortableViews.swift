// CPU subset. Unsupported view APIs should produce compiler errors.
import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

func stJSON(_ value: Any) -> Any {
    if let items = value as? [String:Any] { return items.mapValues(stJSON) }
    if let items = value as? [Any] { return items.map(stJSON) }
    if let number = value as? CGFloat { return Double(number) }
    return value
}

struct UIColor {
    let rgba: [CGFloat]
    init(red: CGFloat, green: CGFloat, blue: CGFloat, alpha: CGFloat) {
        rgba = [red, green, blue, alpha]
    }
    init(white: CGFloat, alpha: CGFloat) {
        self.init(red: white, green: white, blue: white, alpha: alpha)
    }
    init(rgb: UInt32, alpha: CGFloat = 1) {
        self.init(red: CGFloat(rgb >> 16 & 255)/255, green: CGFloat(rgb >> 8 & 255)/255,
                  blue: CGFloat(rgb & 255)/255, alpha: alpha)
    }
    func withAlphaComponent(_ a: CGFloat) -> UIColor {
        UIColor(red: rgba[0], green: rgba[1], blue: rgba[2], alpha: a)
    }
    var cgColor: UIColor { self }
    static let clear = UIColor(white: 0, alpha: 0)
    static let white = UIColor(white: 1, alpha: 1)
    static let black = UIColor(white: 0, alpha: 1)
    static let red = UIColor(rgb: 0xff0000)
    static let blue = UIColor(rgb: 0x0000ff)
    static let green = UIColor(rgb: 0x00ff00)
    static let gray = UIColor(white: 0.5, alpha: 1)
}

final class CALayer {
    var cornerRadius: CGFloat = 0
    var borderWidth: CGFloat = 0
    var borderColor: UIColor?
    var backgroundColor: UIColor?
    var masksToBounds = false
}

class UIView {
    var frame: CGRect
    var bounds: CGRect {
        CGRect(origin: .zero, size: frame.size)
    }
    var center: CGPoint {
        get { CGPoint(x: frame.midX, y: frame.midY) }
        set { frame.origin = CGPoint(x: newValue.x-frame.width/2, y: newValue.y-frame.height/2) }
    }
    let layer = CALayer()
    var backgroundColor: UIColor? {
        get { layer.backgroundColor }
        set { layer.backgroundColor = newValue }
    }
    var clipsToBounds: Bool {
        get { layer.masksToBounds }
        set { layer.masksToBounds = newValue }
    }
    var isHidden = false
    var isUserInteractionEnabled = true
    var alpha: CGFloat = 1
    var tag = 0
    private(set) var subviews: [UIView] = []
    private(set) weak var superview: UIView?
    init(frame: CGRect = .zero) { self.frame = frame }
    required init?(coder: NSCoder) { fatalError("Storyboard loading is not supported") }
    func removeFromSuperview() {
        superview?.subviews.removeAll { $0 === self }
        superview = nil
    }
    func insertSubview(_ child: UIView, at index: Int) {
        child.removeFromSuperview()
        child.superview = self
        subviews.insert(child, at: index)
    }
    func addSubview(_ child: UIView) {
        child.removeFromSuperview()
        insertSubview(child, at: subviews.count)
    }
    func layoutSubviews() {}
    func layoutIfNeeded() {
        layoutSubviews()
        for child in subviews { child.layoutIfNeeded() }
    }
    func setNeedsLayout() {}
    func stNode() -> [String:Any] {
        var node: [String: Any] = [
            "type": String(describing: type(of:self)), "frame":[frame.minX,frame.minY,frame.width,frame.height],
            "alpha":alpha, "hidden":isHidden, "clip":clipsToBounds, "radius":layer.cornerRadius,
            "border":layer.borderWidth, "children":subviews.map { $0.stNode() }]
        node["fill"] = backgroundColor?.rgba
        node["stroke"] = layer.borderColor?.rgba
        if let label = self as? UILabel, let text = label.text {
            node["text"] = text
            node["color"] = label.textColor.rgba
            node["fontSize"] = label.font.pointSize
            node["weight"] = label.font.weight.rawValue
            node["alignment"] = label.textAlignment.rawValue
        }
        if let image = self as? UIImageView, let name = image.image?.name {
            node["asset"] = name
            node["mode"] = image.contentMode.rawValue
        }
        return node
    }
}

struct UIFont {
    enum Weight: String { case regular = "Regular", medium = "Medium", semibold = "SemiBold", bold = "Bold" }
    let pointSize: CGFloat
    let weight: Weight
    static func systemFont(ofSize size: CGFloat, weight: Weight = .regular) -> UIFont {
        UIFont(pointSize: size, weight: weight)
    }
    static func boldSystemFont(ofSize size: CGFloat) -> UIFont { systemFont(ofSize: size, weight: .bold) }
}
enum NSTextAlignment: String { case left, right, center }
class UILabel: UIView {
    var text: String?
    var textColor = UIColor.black
    var font = UIFont.systemFont(ofSize: 17)
    var textAlignment = NSTextAlignment.left
}
struct UIImage {
    let name: String
    init?(named: String) { name = named }
}
class UIImageView: UIView {
    enum ContentMode: String { case scaleToFill, scaleAspectFit, scaleAspectFill }
    var contentMode = ContentMode.scaleToFill
    var image: UIImage?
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
