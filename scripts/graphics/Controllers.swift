import Foundation

public enum UIInterfaceOrientation:Int {
    case unknown,portrait,portraitUpsideDown,landscapeLeft,landscapeRight
    public var isPortrait:Bool { self == .portrait || self == .portraitUpsideDown }
    public var isLandscape:Bool { self == .landscapeLeft || self == .landscapeRight }
}
public struct UIInterfaceOrientationMask:OptionSet {
    public let rawValue:UInt
    public init(rawValue:UInt) { self.rawValue=rawValue }
    public static let portrait=Self(rawValue:2)
    public static let portraitUpsideDown=Self(rawValue:4)
    public static let landscapeLeft=Self(rawValue:8)
    public static let landscapeRight=Self(rawValue:16)
    public static let landscape:Self=[.landscapeLeft,.landscapeRight]
    public static let all:Self=[.portrait,.landscape,.portraitUpsideDown]
    public static let allButUpsideDown:Self=[.portrait,.landscape]
}
public enum UIDeviceOrientation:Int {
    case unknown,portrait,portraitUpsideDown,landscapeLeft,landscapeRight,faceUp,faceDown
    public var isPortrait:Bool { self == .portrait || self == .portraitUpsideDown }
    public var isLandscape:Bool { self == .landscapeLeft || self == .landscapeRight }
    public var isValidInterfaceOrientation:Bool { isPortrait || isLandscape }
}
public enum UIStatusBarStyle:Int {
    case `default`,lightContent
    case darkContent=3
    public static let blackOpaque=Self.lightContent
    public static let blackTranslucent=Self.lightContent
}
public enum UIStatusBarAnimation:Int { case none,fade,slide }
public enum UIKeyboardAppearance:Int { case `default`,dark,light }
public enum UIKeyboardType:Int { case `default`,asciiCapable,numbersAndPunctuation,URL,numberPad,phonePad,namePhonePad,emailAddress,decimalPad,twitter,webSearch,asciiCapableNumberPad }
public enum UIReturnKeyType:Int { case `default`,go,google,join,next,route,search,send,yahoo,done,emergencyCall,`continue` }
public struct UIRectEdge:OptionSet {
    public let rawValue:UInt
    public init(rawValue:UInt) { self.rawValue=rawValue }
    public static let top=Self(rawValue:1)
    public static let left=Self(rawValue:2)
    public static let bottom=Self(rawValue:4)
    public static let right=Self(rawValue:8)
    public static let all:Self=[.top,.bottom,.left,.right]
}
public struct UIEventButtonMask:OptionSet {
    public let rawValue:Int
    public init(rawValue:Int){ self.rawValue=rawValue }
    public static let primary=Self(rawValue:1)
    public static let secondary=Self(rawValue:2)
}
public final class UIDevice {
    public static let current=UIDevice()
    public static let orientationDidChangeNotification=Notification.Name("UIDeviceOrientationDidChangeNotification")
    public var userInterfaceIdiom:UIUserInterfaceIdiom {
        let w=UIScreen.main.bounds
        return min(w.width,w.height)>=768 ? .pad : .phone
    }
    public var model:String { userInterfaceIdiom == .phone ? "iPhone" : "iPad" }
    public var systemVersion:String { ProcessInfo.processInfo.environment["ST_SYSTEM_VERSION"] ?? "26.0" }
    private var requested:UIDeviceOrientation?
    public var orientation:UIDeviceOrientation { requested ?? (UIScreen.main.bounds.width>UIScreen.main.bounds.height ? .landscapeLeft : .portrait) }
    public func setValue(_ value:Any?,forKey key:String) {
        if key=="orientation", let n=value as? Int, let o=UIDeviceOrientation(rawValue:n) {
            requested=o
            NotificationCenter.default.post(name:Self.orientationDidChangeNotification,object:self)
        }
    }
}
open class UIScene:NSObject {
    public enum ActivationState:Int { case unattached = -1,foregroundActive,foregroundInactive,background }
    public var activationState:ActivationState = .foregroundActive
    public static let willDeactivateNotification=Notification.Name("UISceneWillDeactivateNotification")
    public static let didActivateNotification=Notification.Name("UISceneDidActivateNotification")
    public static let willEnterForegroundNotification=Notification.Name("UISceneWillEnterForegroundNotification")
    public static let didEnterBackgroundNotification=Notification.Name("UISceneDidEnterBackgroundNotification")
}
open class UIWindowScene:UIScene {
    public struct GeometryPreferences {
        public let mask:UIInterfaceOrientationMask
        public static func iOS(interfaceOrientations:UIInterfaceOrientationMask)->Self { Self(mask:interfaceOrientations) }
    }
    public func requestGeometryUpdate(_ preferences:GeometryPreferences,errorHandler:((Error)->Void)?=nil) {
        if preferences.mask.rawValue & (1<<interfaceOrientation.rawValue) != 0 { return }
        for item:UIInterfaceOrientation in [.portrait,.landscapeLeft,.landscapeRight,.portraitUpsideDown]
            where preferences.mask.rawValue & (1<<item.rawValue) != 0 {
            interfaceOrientation=item
            for window in windows { window._update(toInterfaceOrientation:Int32(item.rawValue),duration:0,force:true) }
            return
        }
        errorHandler?(NSError(domain:"UIWindowScene",code:1))
    }
    public let screen=UIScreen.main
    public var interfaceOrientation:UIInterfaceOrientation=UIDevice.current.orientation.isPortrait ? .portrait : .landscapeLeft
    public var windows:[UIWindow] { UIApplication.shared.windows.filter { $0.windowScene===self } }
    public var keyWindow:UIWindow? { windows.first { $0.isKeyWindow } }
}
open class UIWindow:UIView {
    public struct Level:RawRepresentable,Comparable {
        public let rawValue:CGFloat
        public init(rawValue:CGFloat){ self.rawValue=rawValue }
        public static func <(a:Level,b:Level) -> Bool { a.rawValue<b.rawValue }
        public static let normal=Level(rawValue:0)
        public static let statusBar=Level(rawValue:1000)
        public static let alert=Level(rawValue:2000)
    }
    private var stTraits = UITraitCollection.current
    private var stLastLayoutSize = CGSize.zero
    private var stHasLayout = false
    private var stPendingTransitionDuration: TimeInterval = 0.3
    open override var traitCollection:UITraitCollection { stTraits }
    public var windowLevel:Level = .normal
    public var windowScene:UIWindowScene?=UIWindowScene()
    public var screen=UIScreen.main
    public var isKeyWindow:Bool { UIApplication.shared.keyWindow === self }
    public var rootViewController:UIViewController? {
        willSet {
            if let old=rootViewController,old.isViewLoaded {
                old.viewWillDisappear(false); old.view.removeFromSuperview(); old.viewDidDisappear(false)
            }
        }
        didSet {
            if let new=rootViewController {
                new.loadViewIfNeeded()
                new.view.frame=bounds
                new.viewWillAppear(false)
                addSubview(new.view)
                new.stLayout()
                new.viewDidAppear(false)
            }
        }
    }
    public override init(frame:CGRect) {
        super.init(frame:frame)
        isHidden=true
        stLastLayoutSize=frame.size
        stTraits=UITraitCollection(size:frame.size,userInterfaceStyle:UITraitCollection.current.userInterfaceStyle)
    }
    public convenience init(windowScene:UIWindowScene) {
        self.init(frame:windowScene.screen.bounds)
        self.windowScene=windowScene
    }
    public required init?(coder:NSCoder){ return nil }
    open func motionEnded(_ motion:UIEvent.EventSubtype,with event:UIEvent?) {}
    open func sendEvent(_ event:UIEvent) {
        guard let touch=event.allTouches?.first else { return }
        switch touch.phase {
        case .began: stBeginTouch(touch.location(in:self))
        case .moved: stMoveTouch(touch.location(in:self))
        case .ended: stEndTouch()
        case .cancelled: stCancelTouch()
        case .stationary: break
        }
    }
    open func _update(toInterfaceOrientation raw:Int32,duration:Double,force:Bool) {
        guard let o=UIInterfaceOrientation(rawValue:Int(raw)) else { return }
        if o.isPortrait != (bounds.height>=bounds.width) {
            stPendingTransitionDuration=duration
            frame.size=CGSize(width:bounds.height,height:bounds.width)
        }
        windowScene?.interfaceOrientation=o
        layoutIfNeeded()
    }
    public func makeKey() { UIApplication.shared.keyWindow=self }
    public func makeKeyAndVisible() { makeKey(); isHidden=false; layoutIfNeeded() }
    public func resignKey() { if isKeyWindow { UIApplication.shared.keyWindow=nil } }
    private func stControllers() -> [UIViewController] {
        guard let root=rootViewController else { return [] }
        var result=[UIViewController]()
        func visit(_ controller:UIViewController) {
            result.append(controller)
            for child in controller.children { visit(child) }
            if let presented=controller.presentedViewController { visit(presented) }
        }
        visit(root)
        return result
    }
    private func stRefreshTraits() -> Bool {
        let previous=stTraits
        let current=UITraitCollection(size:bounds.size,userInterfaceStyle:UITraitCollection.current.userInterfaceStyle)
        stTraits=current
        return !previous.stMatches(current)
    }
    open override func layoutSubviews() {
        let size=bounds.size
        let first = !stHasLayout
        let resized = !first && size != stLastLayoutSize
        if first { stHasLayout=true; stLastLayoutSize=size }
        if resized { stLastLayoutSize=size }
        let previousTraits=stTraits
        let traitsChanged=stRefreshTraits()
        if resized {
            let duration=stPendingTransitionDuration
            stPendingTransitionDuration=0.3
            let coordinator=STTransitionCoordinator(duration)
            let controllers=stControllers()
            for controller in controllers { controller.stActiveTransitionCoordinator=coordinator }
            for controller in controllers { controller.viewWillTransition(to:size,with:coordinator) }
            for controller in controllers { controller.stActiveTransitionCoordinator=nil }
            if traitsChanged { for controller in controllers { controller.traitCollectionDidChange(previousTraits) } }
        } else if traitsChanged {
            for controller in stControllers() { controller.traitCollectionDidChange(previousTraits) }
        }
        guard let root=rootViewController else { return }
        root.view.frame=bounds
        if let presented=root.presentedViewController, let v=presented.viewIfLoaded, v.superview === self { v.frame=bounds }
        root.view.stSafeAreaDidChange()
        root.stLayout()
        if let presented=root.presentedViewController, let v=presented.viewIfLoaded, v.superview === self {
            v.stSafeAreaDidChange()
            presented.stLayout()
        }
    }
}

public enum UIModalPresentationStyle:Int {
    case automatic = -2, none = -1, fullScreen,pageSheet,formSheet,currentContext,custom,overFullScreen,overCurrentContext,popover,blurOverFullScreen
}
public enum UIModalTransitionStyle:Int { case coverVertical,flipHorizontal,crossDissolve,partialCurl }
public protocol UIViewControllerTransitionCoordinatorContext:AnyObject {
    var isCancelled:Bool { get }
    var transitionDuration:TimeInterval { get }
}
public protocol UIViewControllerTransitionCoordinator:UIViewControllerTransitionCoordinatorContext {
    @discardableResult func animate(alongsideTransition:((UIViewControllerTransitionCoordinatorContext)->Void)?,
                                   completion:((UIViewControllerTransitionCoordinatorContext)->Void)?) -> Bool
}
final class STTransitionCoordinator:UIViewControllerTransitionCoordinator {
    let transitionDuration:TimeInterval
    var isCancelled:Bool { false }
    init(_ duration:TimeInterval) { transitionDuration=max(0,duration) }
    @discardableResult func animate(alongsideTransition:((UIViewControllerTransitionCoordinatorContext)->Void)?,
                                   completion:((UIViewControllerTransitionCoordinatorContext)->Void)?) -> Bool {
        alongsideTransition?(self)
        completion?(self)
        return true
    }
}

open class UIViewController:UIResponder {
    #if ST_OBJC
    var nativeController:STObject?
    #endif
    private var backing:UIView?
    private var loading=false
    open var view:UIView! {
        get { loadViewIfNeeded(); return backing }
        set {
            backing=newValue
            newValue?.stOwnerController=self
            newValue?.stSetAdditionalSafeAreaInsets(additionalSafeAreaInsets)
            if !loading { newValue?.stUpdateSafeArea() }
        }
    }
    open var isViewLoaded:Bool { backing != nil }
    open var viewIfLoaded:UIView? { backing }
    open func loadView() { view=UIView(frame:UIScreen.main.bounds) }
    public func loadViewIfNeeded() {
        guard backing == nil && !loading else { return }
        loading=true
        loadView()
        loading=false
        precondition(backing != nil,"loadView must assign a view")
        backing?.stOwnerController=self
        backing?.stSetAdditionalSafeAreaInsets(additionalSafeAreaInsets)
        viewDidLoad()
        backing?.stUpdateSafeArea()
    }
    public override convenience init() { self.init(nibName:nil,bundle:nil) }
    public init(nibName:String?,bundle:Bundle?) {
        precondition(nibName==nil,"Nib loading needs a compiled resource")
        super.init()
    }
    public required init?(coder:NSCoder) { return nil }
    open var title:String?
    open var extendedLayoutIncludesOpaqueBars=false
    open var navigationItem=UINavigationItem()
    open var navigationController:UINavigationController? { (parent as? UINavigationController) ?? parent?.navigationController }
    public private(set) weak var parent:UIViewController?
    public private(set) var children=[UIViewController]()
    public private(set) weak var presentingViewController:UIViewController?
    private var presented:UIViewController?
    open var presentedViewController:UIViewController? { presented }
    open var modalPresentationStyle:UIModalPresentationStyle = .automatic
    open var modalTransitionStyle:UIModalTransitionStyle = .coverVertical
    open var isModalInPresentation=false
    open var edgesForExtendedLayout:UIRectEdge = .all
    open var preferredContentSize:CGSize = .zero
    open var preferredStatusBarStyle:UIStatusBarStyle { .default }
    open var prefersStatusBarHidden:Bool { false }
    open var preferredStatusBarUpdateAnimation:UIStatusBarAnimation { .fade }
    open var preferredScreenEdgesDeferringSystemGestures:UIRectEdge { [] }
    open var prefersHomeIndicatorAutoHidden:Bool { false }
    open var supportedInterfaceOrientations:UIInterfaceOrientationMask { .allButUpsideDown }
    open var shouldAutorotate:Bool { true }
    private var stLastSafeAreaInsets:UIEdgeInsets = .zero
    var stActiveTransitionCoordinator:UIViewControllerTransitionCoordinator?
    open var additionalSafeAreaInsets:UIEdgeInsets = .zero {
        didSet {
            guard additionalSafeAreaInsets != oldValue else { return }
            guard let view=viewIfLoaded else { return }
            view.stSetAdditionalSafeAreaInsets(additionalSafeAreaInsets)
            view.stSafeAreaDidChange()
        }
    }
    open var traitCollection:UITraitCollection { viewIfLoaded?.traitCollection ?? UITraitCollection.current }
    open var transitionCoordinator:UIViewControllerTransitionCoordinator? { stActiveTransitionCoordinator }
    open func traitCollectionDidChange(_ previousTraitCollection:UITraitCollection?) {}
    open func viewSafeAreaInsetsDidChange() {}
    func stUpdateSafeAreaInsets(_ insets:UIEdgeInsets) {
        guard insets != stLastSafeAreaInsets else { return }
        stLastSafeAreaInsets=insets
        viewSafeAreaInsetsDidChange()
    }
    public static func attemptRotationToDeviceOrientation() {
        let o=UIDevice.current.orientation
        UIApplication.shared.keyWindow?._update(toInterfaceOrientation:Int32(o.rawValue),duration:0,force:false)
    }
    open func viewDidLoad() {}
    open func viewWillAppear(_ animated:Bool) {}
    open func viewDidAppear(_ animated:Bool) {}
    open func viewWillDisappear(_ animated:Bool) {}
    open func viewDidDisappear(_ animated:Bool) {}
    open func viewWillLayoutSubviews() {}
    open func viewDidLayoutSubviews() {}
    open func viewWillTransition(to size:CGSize,with coordinator:UIViewControllerTransitionCoordinator) {}
    open func didReceiveMemoryWarning() {}
    open func setNeedsStatusBarAppearanceUpdate() { backing?.setNeedsLayout() }
    open func setNeedsUpdateOfSupportedInterfaceOrientations() { backing?.setNeedsLayout() }
    open func setNeedsUpdateOfScreenEdgesDeferringSystemGestures() { backing?.setNeedsLayout() }
    open func setNeedsUpdateOfHomeIndicatorAutoHidden() { backing?.setNeedsLayout() }
    open func willMove(toParent parent:UIViewController?) {}
    open func didMove(toParent parent:UIViewController?) {}
    open func addChild(_ child:UIViewController) {
        guard child.parent !== self else { return }
        child.removeFromParent()
        child.willMove(toParent:self); child.parent=self
        children.append(child)
    }
    open func removeFromParent() {
        guard let parent else { return }
        parent.children.removeAll { $0 === self }
        self.parent=nil; didMove(toParent:nil)
    }
    func stLayout() {
        viewWillLayoutSubviews()
        view.layoutIfNeeded()
        viewDidLayoutSubviews()
    }
    private var appearing=false,animatedAppearance=false
    public func beginAppearanceTransition(_ appearing:Bool,animated:Bool) {
        self.appearing=appearing; animatedAppearance=animated
        if appearing { viewWillAppear(animated) } else { viewWillDisappear(animated) }
    }
    public func endAppearanceTransition() {
        if appearing { viewDidAppear(animatedAppearance) } else { viewDidDisappear(animatedAppearance) }
    }
    open func present(_ next:UIViewController,animated:Bool,completion:(()->Void)?=nil) {
        if let presented { presented.present(next,animated:animated,completion:completion); return }
        let container:UIView=view.window ?? view
        presented=next; next.presentingViewController=self
        next.view.frame=container.bounds
        next.beginAppearanceTransition(true,animated:animated)
        container.addSubview(next.view)
        next.stLayout()
        next.transition(entering:true,animated:animated) { next.endAppearanceTransition(); completion?() }
    }
    open func dismiss(animated:Bool,completion:(()->Void)?=nil) {
        let dismissed=presented ?? self
        guard let presenter=dismissed.presentingViewController else { completion?(); return }
        dismissed.beginAppearanceTransition(false,animated:animated)
        dismissed.transition(entering:false,animated:animated) {
            dismissed.view.removeFromSuperview()
            presenter.presented=nil; dismissed.presentingViewController=nil
            dismissed.endAppearanceTransition(); completion?()
        }
    }
    func transition(entering:Bool,animated:Bool,horizontal:Bool=false,completion:@escaping ()->Void) {
        if !animated { completion(); return }
        let fade=modalTransitionStyle == .crossDissolve && !horizontal
        let a=CABasicAnimation(keyPath:fade ? "opacity" : horizontal ? "position.x" : "position.y")
        let current=fade ? Double(view.alpha) : Double(horizontal ? view.center.x : view.center.y)
        let off=fade ? 0 : current+Double(horizontal ? view.bounds.width : view.bounds.height)
        a.fromValue=entering ? off : current
        a.toValue=entering ? current : off
        a.duration=0.35
        a.timingFunction=CAMediaTimingFunction(name:.easeInEaseOut)
        CATransaction.begin()
        CATransaction.setCompletionBlock(completion)
        view.layer.add(a,forKey:"st.transition")
        CATransaction.commit()
    }
}

open class UINavigationItem:NSObject {
    #if ST_OBJC
    lazy var nativeItem=STObject("UINavigationItem")
    public var title:String? { didSet { try? nativeItem.set("title",(title as Any?) ?? NSNull()) } }
    #else
    public var title:String?
    #endif
    public var titleView:UIView?
    public var leftBarButtonItem:UIBarButtonItem?
    public var rightBarButtonItem:UIBarButtonItem?
    public var leftBarButtonItems:[UIBarButtonItem]?
    public var rightBarButtonItems:[UIBarButtonItem]?
    public var backBarButtonItem:UIBarButtonItem?
    public var hidesBackButton=false
    public override init() {}
    public init(title:String) { self.title=title }
}
open class UIBarButtonItem:NSObject {
    public enum Style:Int { case plain,done }
    #if ST_OBJC
    lazy var nativeItem=STObject("UIBarButtonItem")
    public var title:String? { didSet { try? nativeItem.set("title",(title as Any?) ?? NSNull()) } }
    #else
    public var title:String?
    #endif
    public var image:UIImage?
    public var style:Style = .plain
    public var customView:UIView?
    public weak var target:AnyObject?
    public var action:Selector?
    public var isEnabled=true
    public override init() {}
    public init(customView:UIView) { self.customView=customView }
    public init(title:String?,style:Style,target:Any?,action:Selector?) {
        self.title=title; self.style=style; self.target=target as AnyObject?; self.action=action
    }
    public init(image:UIImage?,style:Style,target:Any?,action:Selector?) {
        self.image=image; self.style=style; self.target=target as AnyObject?; self.action=action
    }
}
open class UINavigationBar:UIView {
    open var prefersLargeTitles=false
    open var isTranslucent=true
}
open class UINavigationController:UIViewController {
    public let navigationBar=UINavigationBar()
    private var stack=[UIViewController]()
    open var viewControllers:[UIViewController] {
        get { stack }
        set { setViewControllers(newValue,animated:false) }
    }
    open var topViewController:UIViewController? { stack.last }
    open var visibleViewController:UIViewController? { presentedViewController ?? topViewController }
    open var isNavigationBarHidden=false
    public var interactivePopGestureRecognizer:UIGestureRecognizer?=UIPanGestureRecognizer()
    public override init(nibName:String?,bundle:Bundle?) { super.init(nibName:nibName,bundle:bundle) }
    public required init?(coder:NSCoder) { return nil }
    public init(rootViewController:UIViewController) {
        super.init(nibName:nil,bundle:nil)
        stack=[rootViewController]; addChild(rootViewController)
    }
    open override func viewDidLoad() {
        if let top=stack.last { install(top) }
    }
    private func install(_ top:UIViewController) {
        top.view.frame=view.bounds
        view.addSubview(top.view)
        top.stLayout()
        top.didMove(toParent:self)
    }
    open func setNavigationBarHidden(_ hidden:Bool,animated:Bool) { isNavigationBarHidden=hidden }
    open func pushViewController(_ controller:UIViewController,animated:Bool) {
        setViewControllers(stack+[controller],animated:animated)
    }
    @discardableResult open func popViewController(animated:Bool) -> UIViewController? {
        guard stack.count>1, let removed=stack.last else { return nil }
        setViewControllers(Array(stack.dropLast()),animated:animated)
        return removed
    }
    @discardableResult open func popToViewController(_ controller:UIViewController,animated:Bool)->[UIViewController]? {
        guard let index=stack.firstIndex(of:controller) else { return nil }
        let removed=Array(stack.dropFirst(index+1))
        setViewControllers(Array(stack.prefix(index+1)),animated:animated)
        return removed
    }
    open func setViewControllers(_ controllers:[UIViewController],animated:Bool) {
        let old=stack.last, top=controllers.last
        let popping=stack.count>controllers.count
        let removed=stack.filter { !controllers.contains($0) }
        stack=controllers
        for c in removed { c.willMove(toParent:nil) }
        for c in controllers where c.parent !== self { addChild(c) }
        guard old !== top, isViewLoaded else { for c in removed { c.removeFromParent() }; return }
        old?.beginAppearanceTransition(false,animated:animated)
        top?.loadViewIfNeeded(); top?.beginAppearanceTransition(true,animated:animated)
        if let top { install(top) }
        if popping, let old { view.bringSubviewToFront(old.view) }
        let finish:()->Void={
            old?.viewIfLoaded?.removeFromSuperview()
            for c in removed { c.removeFromParent() }
            old?.endAppearanceTransition()
            top?.endAppearanceTransition()
        }
        if let moving=popping ? old : top { moving.transition(entering:!popping,animated:animated,horizontal:true,completion:finish) }
        else { finish() }
    }
}

open class UITabBarItem:NSObject {
    open var title:String?
    open var image:UIImage?
    open var selectedImage:UIImage?
    open var tag:Int=0
    open var isEnabled=true
    #if ST_OBJC
    lazy var nativeItem=STObject("UITabBarItem")
    public var badgeValue:String? { didSet { try? nativeItem.set("badgeValue",(badgeValue as Any?) ?? NSNull()) } }
    #else
    public var badgeValue:String?
    #endif
    public override init() {}
    public init(title:String?,image:UIImage?,tag:Int) { self.title=title;self.image=image;self.tag=tag }
    public init(title:String?,image:UIImage?,selectedImage:UIImage?) { self.title=title;self.image=image;self.selectedImage=selectedImage }
}
#if ST_OBJC
extension UINavigationItem:STNativeProviding {
    public var stNativeHandle:UnsafeMutableRawPointer { nativeItem.handle }
    public func stReadNative() {}
}
extension UIBarButtonItem:STNativeProviding {
    public var stNativeHandle:UnsafeMutableRawPointer { nativeItem.handle }
    public func stReadNative() {}
}
extension UITabBarItem:STNativeProviding {
    public var stNativeHandle:UnsafeMutableRawPointer { nativeItem.handle }
    public func stReadNative() {}
}
#endif
