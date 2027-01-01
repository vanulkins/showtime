// Portable declarative views. User view bodies are type-checked and evaluated by Swift.
@_exported import Foundation
@testable import UIKit

public enum ColorScheme { case light, dark }
public struct EnvironmentValues {
    public var colorScheme: ColorScheme {
        UITraitCollection.current.userInterfaceStyle == .dark ? .dark : .light
    }
    public init() {}
}
@propertyWrapper public struct Environment<Value> {
    let path: KeyPath<EnvironmentValues, Value>
    public init(_ path: KeyPath<EnvironmentValues, Value>) { self.path = path }
    public var wrappedValue: Value { EnvironmentValues()[keyPath:path] }
}

@resultBuilder public enum ViewBuilder {
    @_disfavoredOverload public static func buildBlock(_ views: any View...) -> GroupContent {
        GroupContent(elements:views)
    }
    public static func buildBlock<V: View>(_ v: V) -> V { v }
    public static func buildOptional<C: View>(_ component: C?) -> OptionalContent<C> {
        OptionalContent(content:component)
    }
    public static func buildEither<T: View, F: View>(first component: T) -> ConditionalContent<T,F> {
        ConditionalContent(storage:.first(component))
    }
    public static func buildEither<T: View, F: View>(second component: F) -> ConditionalContent<T,F> {
        ConditionalContent(storage:.second(component))
    }
}
public protocol View {
    associatedtype Body: View
    @ViewBuilder var body: Body { get }
    func stMakeView() -> UIView
}
public extension View {
    func stMakeView() -> UIView {
        guard let host=HostSurface.stBuilding else { return body.stMakeView() }
        host.stPush(String(reflecting:type(of:self)))
        defer { host.stPop() }
        let path=host.stPath
        for (index, child) in Mirror(reflecting:self).children.enumerated() {
            if let state=child.value as? STStateProperty {
                state.stBind(to:host,key:path+"."+(child.label ?? "_\(index)"))
            }
        }
        return body.stMakeView()
    }
    func mask<M: View>(@ViewBuilder _ build: () -> M) -> MaskedView<Self,M> {
        MaskedView(source:self, mask:build())
    }
    func mask<M: View>(_ other: M) -> MaskedView<Self,M> {
        MaskedView(source:self, mask:other)
    }
}

public struct Color: View {
    let value: UIColor
    public init(_ color: UIColor) { value = color }
    public init(uiColor: UIColor) { value = uiColor }
    public init(red: Double, green: Double, blue: Double, opacity: Double = 1) {
        value = UIColor(red:red,green:green,blue:blue,alpha:opacity)
    }
    public static let white = Self(.white)
    public static let black = Self(.black)
    public static let clear = Self(.clear)
    public static let red = Self(.red)
    public static let green = Self(.green)
    public static let blue = Self(.blue)
    public func opacity(_ alpha: Double) -> Self {
        Self(value.withAlphaComponent(alpha*value.rgba[3]))
    }
    public var body: Self { self }
    public func stMakeView() -> UIView {
        let v = UIView()
        v.backgroundColor = value
        return v
    }
}
public struct Text: View {
    let value: String
    var style = Font.system(size:17)
    var color: Color?
    public func font(_ font:Font)->Self { var copy=self; copy.style=font; return copy }
    public func fontWeight(_ weight:Font.Weight)->Self { var copy=self; copy.style.weight=weight; return copy }
    public func foregroundColor(_ color:Color?)->Self { var copy=self; copy.color=color; return copy }
    public init(_ text: String) { value = text }
    public var body: Self { self }
    public func stMakeView() -> UIView {
        let label = UILabel()
        label.text = value
        label.textColor = UITraitCollection.current.userInterfaceStyle == .dark ? .white : .black
        label.font = UIFont.systemFont(ofSize:style.size,weight:style.weight)
        if let color { label.textColor=color.value }
        label.textAlignment = .center
        return label
    }
}
public struct UnitPoint {
    public var x,y: CGFloat
    public init(x:CGFloat,y:CGFloat) { self.x=x; self.y=y }
    public static let top = Self(x:0.5,y:0)
    public static let bottom = Self(x:0.5,y:1)
    public static let leading = Self(x:0,y:0.5)
    public static let trailing = Self(x:1,y:0.5)
    public static let topLeading = Self(x:0,y:0)
    public static let topTrailing = Self(x:1,y:0)
    public static let bottomLeading = Self(x:0,y:1)
    public static let bottomTrailing = Self(x:1,y:1)
    public static let center = Self(x:0.5,y:0.5)
}
public struct Gradient {
    public struct Stop {
        public let color:Color
        public let location:CGFloat
        public init(color:Color,location:CGFloat) { self.color=color; self.location=location }
    }
    let stops:[Stop]
    public init(stops:[Stop]) { self.stops=stops }
    public init(colors:[Color]) {
        stops=colors.enumerated().map { Stop(color:$0.element,location:CGFloat($0.offset)/CGFloat(max(1,colors.count-1))) }
    }
}
private final class GradientSurface: UIView {
    override class var layerClass:AnyClass { CAGradientLayer.self }
}
public struct LinearGradient: View {
    let gradient: Gradient
    let start,end: UnitPoint
    public init(gradient: Gradient,startPoint: UnitPoint,endPoint: UnitPoint) {
        self.gradient=gradient; start=startPoint; end=endPoint
    }
    public init(stops:[Gradient.Stop],startPoint: UnitPoint,endPoint: UnitPoint) {
        self.init(gradient:Gradient(stops:stops),startPoint:startPoint,endPoint:endPoint)
    }
    public init(colors:[Color],startPoint: UnitPoint,endPoint: UnitPoint) {
        self.init(gradient:Gradient(colors:colors),startPoint:startPoint,endPoint:endPoint)
    }
    public var body:Self { self }
    public func stMakeView() -> UIView {
        let view=GradientSurface()
        let layer=view.layer as! CAGradientLayer
        layer.colors=gradient.stops.map { $0.color.value.cgColor }
        layer.locations=gradient.stops.map { NSNumber(value:Double($0.location)) }
        layer.startPoint=CGPoint(x:start.x,y:start.y)
        layer.endPoint=CGPoint(x:end.x,y:end.y)
        return view
    }
}
private protocol STStateProperty {
    func stBind(to host:HostSurface,key:String)
}
private final class EmptySurface: UIView {
    override var intrinsicContentSize:CGSize { .zero }
}
private final class HostSurface: UIView {
    static weak var stBuilding:HostSurface?
    var refresh:(()->UIView)?
    var dirty=false
    var inset:CGFloat=0
    fileprivate var stateSlots:[String:Any]=[:]
    private var visitedStateKeys=Set<String>()
    private var viewPath:[String]=[]
    fileprivate var stPath:String { viewPath.joined(separator:"/") }
    fileprivate func stPush(_ name:String) { viewPath.append(name) }
    fileprivate func stPop() { if !viewPath.isEmpty { viewPath.removeLast() } }
    fileprivate func stValue(for key:String) -> Any? { stateSlots[key] }
    fileprivate func stVisit(_ key:String) { visitedStateKeys.insert(key) }
    fileprivate func stWrite(_ key:String,_ value:Any) { stateSlots[key]=value }
    static func stWithPath<T>(_ name:String,_ build:()->T) -> T {
        guard let host=stBuilding else { return build() }
        host.stPush(name)
        defer { host.stPop() }
        return build()
    }
    func rebuild() {
        guard let refresh else { return }
        dirty=false
        let outer=Self.stBuilding
        Self.stBuilding=self
        defer { Self.stBuilding=outer }
        viewPath.removeAll()
        visitedStateKeys.removeAll()
        let result=refresh()
        stateSlots=stateSlots.filter { visitedStateKeys.contains($0.key) }
        for v in subviews { v.removeFromSuperview() }
        addSubview(result)
    }
    override func layoutSubviews() {
        if dirty { rebuild() }
        for child in subviews { place(child,in:bounds.insetBy(dx:inset,dy:inset),alignment:.center) }
        mask?.frame=bounds
        mask?.layoutIfNeeded()
    }
    override var intrinsicContentSize: CGSize { subviews.first?.intrinsicContentSize ?? super.intrinsicContentSize }
}
public struct MaskedView<Content:View,Mask:View>:View {
    let source:Content
    let mask:Mask
    public var body:Self { self }
    public func stMakeView() -> UIView {
        let view=HostSurface()
        view.addSubview(source.stMakeView())
        view.mask=mask.stMakeView()
        return view
    }
}
public enum Edge {
    public struct Set: OptionSet {
        public let rawValue:Int
        public init(rawValue:Int) { self.rawValue=rawValue }
        public static let top=Self(rawValue:1)
        public static let bottom=Self(rawValue:2)
        public static let leading=Self(rawValue:4)
        public static let trailing=Self(rawValue:8)
        public static let horizontal:Self=[.leading,.trailing]
        public static let vertical:Self=[.top,.bottom]
        public static let all:Self=[.horizontal,.vertical]
    }
}
public struct UIHostingConfiguration<Content:View> {
    let content:Content
    var spacing:CGFloat=0
    public init(@ViewBuilder content:()->Content) { self.content=content() }
    public func margins(_ edges:Edge.Set,_ length:CGFloat) -> Self {
        var copy=self; copy.spacing=length; return copy
    }
    public func makeContentView() -> UIView {
        let host=HostSurface()
        host.inset=spacing
        host.refresh={ content.stMakeView() }
        host.rebuild()
        return host
    }
}
open class UIHostingController<Content:View>:UIViewController {
    public var rootView:Content { didSet { if isViewLoaded { loadView() } } }
    public init(rootView:Content) {
        self.rootView=rootView
        super.init(nibName:nil,bundle:nil)
    }
    public required init?(coder:NSCoder) { return nil }
    open override func loadView() {
        let host=HostSurface(frame:UIScreen.main.bounds)
        host.backgroundColor = UITraitCollection.current.userInterfaceStyle == .dark ? .black : .white
        host.refresh={ [rootView] in rootView.stMakeView() }
        host.rebuild()
        view=host
    }
}


public struct Font {
    public typealias Weight = UIFont.Weight
    let size: CGFloat
    var weight: Weight
    public enum Design { case `default`, rounded, serif, monospaced }
    public static func system(size: CGFloat, weight: Weight = .regular, design:Design = .default) -> Font {
        Font(size:size,weight:weight)
    }
}
public extension UIColor {
    static var systemTeal: UIColor {
        UIColor(rgb:UITraitCollection.current.userInterfaceStyle == .dark ? 0x64d2ff : 0x5ac8fa)
    }
}
public enum Alignment { case center, leading, trailing, top, bottom }
public enum ContentMode { case fit, fill }

private func place(_ child:UIView, in bounds:CGRect, alignment:Alignment) {
    let size=child.intrinsicContentSize
    let w=size.width<0 ? bounds.width : size.width
    let h=size.height<0 ? bounds.height : size.height
    let x = alignment == .leading ? bounds.minX : alignment == .trailing ? bounds.maxX-w : bounds.midX-w/2
    let y = alignment == .top ? bounds.minY : alignment == .bottom ? bounds.maxY-h : bounds.midY-h/2
    child.frame=CGRect(x:x,y:y,width:w,height:h)
}

private final class FrameSurface: UIView {
    var width,height:CGFloat?
    var alignment=Alignment.center
    override var intrinsicContentSize:CGSize {
        let size=subviews[0].intrinsicContentSize
        return CGSize(width:width ?? size.width,height:height ?? size.height)
    }
    override func layoutSubviews() { place(subviews[0], in:bounds,alignment:alignment) }
}
public struct Framed<Content:View>:View {
    let content:Content
    let width,height:CGFloat?
    let alignment:Alignment
    public var body:Self { self }
    public func stMakeView()->UIView {
        let v=FrameSurface()
        v.width=width
        v.height=height
        v.alignment=alignment
        v.addSubview(content.stMakeView())
        return v
    }
}
public extension View {
    func frame(width:CGFloat?=nil,height:CGFloat?=nil,alignment:Alignment = .center)->Framed<Self> {
        Framed(content:self,width:width,height:height,alignment:alignment)
    }
    func edgesIgnoringSafeArea(_ edges:Edge.Set)->Self { self }
}
private final class FlexibleImage: UIImageView {
    override var intrinsicContentSize:CGSize { CGSize(width:-1,height:-1) }
}
public struct Image: View {
    let name:String
    var flexible=false
    var aspect:ContentMode?
    public init(_ name:String) { self.name=name }
    public func resizable()->Self { var copy=self; copy.flexible=true; return copy }
    public func aspectRatio(contentMode: ContentMode)->Self { var copy=self; copy.aspect=contentMode; return copy }
    public func scaledToFit()->Self { aspectRatio(contentMode:.fit) }
    public func scaledToFill()->Self { aspectRatio(contentMode:.fill) }
    public var body:Self { self }
    public func stMakeView() -> UIView {
        let v:UIImageView = flexible ? FlexibleImage(frame:.zero) : UIImageView(frame:.zero)
        guard let image=UIImage(named:name) else { preconditionFailure("Missing image: "+name) }
        v.image=image
        if let aspect { v.contentMode = aspect == .fit ? .scaleAspectFit : .scaleAspectFill }
        return v
    }
}

public struct EmptyView: View {
    public init() {}
    public var body:Self { self }
    public func stMakeView()->UIView { EmptySurface() }
}
public struct OptionalContent<Content:View>:View {
    let content:Content?
    public var body:Self { self }
    public func stMakeView()->UIView { content?.stMakeView() ?? EmptySurface() }
}
public struct ConditionalContent<TrueContent:View,FalseContent:View>:View {
    enum Storage { case first(TrueContent), second(FalseContent) }
    let storage:Storage
    public var body:Self { self }
    public func stMakeView()->UIView {
        switch storage {
        case .first(let content): return content.stMakeView()
        case .second(let content): return content.stMakeView()
        }
    }
}
public struct GroupContent: View {
    let elements: [any View]
    public var body:Self { self }
    public func stMakeView()->UIView { StackSurface(elements,.vertical,nil,.center) }
}
private enum Direction { case horizontal,vertical,overlay }
private final class StackSurface: UIView {
    let direction:Direction
    let gap:CGFloat
    let alignment:Alignment
    init(_ children:[any View],_ direction:Direction,_ spacing:CGFloat?,_ alignment:Alignment) {
        self.direction=direction
        self.alignment=alignment
        self.gap=spacing ?? 8
        super.init(frame:.zero)
        for (index, child) in children.enumerated() {
            addSubview(HostSurface.stWithPath("\(index)") { child.stMakeView() })
        }
    }
    required init?(coder:NSCoder) { return nil }
    private func length(_ axis: Bool)->CGFloat {
        let sizes=subviews.map { axis ? $0.intrinsicContentSize.width : $0.intrinsicContentSize.height }
        if sizes.contains(where:{$0<0}) { return -1 }
        if (axis && direction == .horizontal) || (!axis && direction == .vertical) {
            return sizes.reduce(0,+) + CGFloat(max(sizes.count-1,0))*gap
        }
        return sizes.max() ?? 0
    }
    override var intrinsicContentSize: CGSize { CGSize(width:length(true),height:length(false)) }
    override func layoutSubviews() {
        if direction == .overlay {
            for child in subviews { place(child,in:bounds,alignment:alignment) }
            return
        }
        let horizontal=direction == .horizontal
        let available=horizontal ? bounds.width : bounds.height
        let sizes=subviews.map { horizontal ? $0.intrinsicContentSize.width : $0.intrinsicContentSize.height }
        let fixed=sizes.filter{$0>=0}.reduce(0,+)+CGFloat(max(0,sizes.count-1))*gap
        let flex=sizes.filter{$0<0}.count
        let share=max(0,available-fixed)/CGFloat(max(flex,1))
        var offset:CGFloat=flex>0 ? 0 : (available-fixed)/2
        for (i,v) in subviews.enumerated() {
            let item=sizes[i]<0 ? share : sizes[i]
            let box=horizontal ? CGRect(x:offset,y:0,width:item,height:bounds.height)
                               : CGRect(x:0,y:offset,width:bounds.width,height:item)
            place(v,in:box,alignment:alignment)
            offset += item+gap
        }
    }
}
private func elements(_ content:any View)->[any View] {
    (content as? GroupContent)?.elements ?? [content]
}
public struct VStack<Content:View>:View {
    let content:Content
    let alignment:Alignment
    let spacing:CGFloat?
    public init(alignment:Alignment = .center,spacing:CGFloat?=nil,@ViewBuilder content:()->Content) {
        self.content=content(); self.spacing=spacing; self.alignment=alignment
    }
    public var body:Self { self }
    public func stMakeView()->UIView { StackSurface(elements(content),.vertical,spacing,alignment) }
}
public struct HStack<Content:View>:View {
    let content:Content
    let alignment:Alignment
    let spacing:CGFloat?
    public init(alignment:Alignment = .center,spacing:CGFloat?=nil,@ViewBuilder content:()->Content) {
        self.content=content(); self.spacing=spacing; self.alignment=alignment
    }
    public var body:Self { self }
    public func stMakeView()->UIView { StackSurface(elements(content),.horizontal,spacing,alignment) }
}
public struct ZStack<Content:View>:View {
    let content:Content
    let alignment:Alignment
    public init(alignment:Alignment = .center,@ViewBuilder content:()->Content) {
        self.content=content(); self.alignment=alignment
    }
    public var body:Self { self }
    public func stMakeView()->UIView { StackSurface(elements(content),.overlay,nil,alignment) }
}
public struct Spacer:View {
    public init() {}
    public var body:Self { self }
    public func stMakeView()->UIView { UIView() }
}


@propertyWrapper public struct State<Value> {
    private final class Storage {
        var value:Value
        weak var host:HostSurface?
        var key:String?
        init(_ value:Value) { self.value=value }
    }
    private let storage:Storage
    public init(wrappedValue:Value) { storage=Storage(wrappedValue) }
    public init(initialValue:Value) { storage=Storage(initialValue) }
    public var wrappedValue:Value {
        get {
            if storage.host == nil, let current=HostSurface.stBuilding { storage.host=current }
            return storage.value
        }
        nonmutating set {
            storage.value=newValue
            if let host=storage.host {
                if let key=storage.key { host.stWrite(key,newValue) }
                host.dirty=true
                host.setNeedsLayout()
            }
        }
    }
    public var projectedValue:Binding<Value> {
        Binding(get:{ wrappedValue },set:{ wrappedValue=$0 })
    }
}
extension State:STStateProperty {
    fileprivate func stBind(to host:HostSurface,key:String) {
        if let saved=host.stValue(for:key) as? Value {
            storage.value=saved
        } else {
            host.stWrite(key,storage.value)
        }
        storage.host=host
        storage.key=key
        host.stVisit(key)
    }
}
@propertyWrapper public struct Binding<Value> {
    private let getter:()->Value
    private let setter:(Value)->Void
    public init(get:@escaping ()->Value,set:@escaping (Value)->Void) {
        getter=get; setter=set
    }
    public var wrappedValue:Value {
        get { getter() }
        nonmutating set { setter(newValue) }
    }
    public var projectedValue:Binding<Value> { self }
}
private final class PressSurface: UIControl {
    override var intrinsicContentSize: CGSize { subviews[0].intrinsicContentSize }
    override func layoutSubviews() { subviews[0].frame=bounds }
}
public struct Button<Label:View>:View {
    let label:Label
    let action:()->Void
    public init(action:@escaping ()->Void,@ViewBuilder label:()->Label) {
        self.label=label(); self.action=action
    }
    public init(_ title:String,action:@escaping ()->Void) where Label==Text {
        self.label=Text(title).foregroundColor(Color(UIColor(rgb:0x007aff)))
        self.action=action
    }
    public var body:Self { self }
    public func stMakeView()->UIView {
        let v=PressSurface()
        let child=label.stMakeView()
        child.isUserInteractionEnabled=false
        v.addSubview(child)
        v.addAction(UIAction { _ in action() },for:.touchUpInside)
        return v
    }
}
private final class PaddingSurface:UIView {
    var padding=UIEdgeInsets.zero
    override var intrinsicContentSize:CGSize {
        let size=subviews[0].intrinsicContentSize
        return CGSize(width:size.width<0 ? -1 : size.width+padding.left+padding.right,
                      height:size.height<0 ? -1 : size.height+padding.top+padding.bottom)
    }
    override func layoutSubviews() {
        subviews[0].frame=bounds.inset(by:padding)
    }
}
public struct Modified<Content:View>:View {
    let content:Content
    let transform:(UIView)->UIView
    public var body:Self { self }
    public func stMakeView()->UIView { transform(content.stMakeView()) }
}
private func applyLabels(_ v:UIView,_ body:(UILabel)->Void) {
    if let label=v as? UILabel { body(label) }
    for child in v.subviews { applyLabels(child,body) }
}
public extension View {
    func padding(_ length:CGFloat)->Modified<Self> { padding(.all,length) }
    func padding(_ edges: Edge.Set = .all,_ length:CGFloat = 16)->Modified<Self> {
        Modified(content:self) { child in
            let v=PaddingSurface()
            v.padding=UIEdgeInsets(top:edges.contains(.top) ? length:0,
                                   left:edges.contains(.leading) ? length:0,
                                   bottom:edges.contains(.bottom) ? length:0,
                                   right:edges.contains(.trailing) ? length:0)
            v.addSubview(child)
            return v
        }
    }
    func foregroundColor(_ color:Color)->Modified<Self> {
        Modified(content:self) { v in
            applyLabels(v) { $0.textColor=color.value }
            return v
        }
    }
    func font(_ font:Font)->Modified<Self> {
        Modified(content:self) { v in
            applyLabels(v) { $0.font=UIFont.systemFont(ofSize:font.size,weight:font.weight) }
            return v
        }
    }
    func background(_ color:Color)->Modified<Self> {
        Modified(content:self) { v in v.backgroundColor=color.value; return v }
    }
    func cornerRadius(_ value:CGFloat)->Modified<Self> {
        Modified(content:self) { v in
            v.layer.cornerRadius=value
            v.clipsToBounds=true
            return v
        }
    }
}
