import Foundation

public struct UIReservedRegion {
    public enum Kind { case occlusion,division }
    public let kind:Kind
    public var isActive:Bool
    public var frame:CGRect
    public init(kind:Kind,frame:CGRect,isActive:Bool=true) {
        self.kind=kind; self.frame=frame; self.isActive=isActive
    }
}
public extension UIView {
    func reservedRegions(kind:UIReservedRegion.Kind) -> [UIReservedRegion] {
        let own=stReservedRegions.filter { $0.kind==kind }
        guard let parent=superview else { return own }
        let inherited=parent.reservedRegions(kind:kind).compactMap { region -> UIReservedRegion? in
            var value=region
            value.frame=convert(region.frame,from:parent).intersection(bounds)
            return value.frame.isEmpty ? nil:value
        }
        return own+inherited
    }
}
public final class UITextInputMode:NSObject {
    public static let currentInputModeDidChangeNotification=Notification.Name("UITextInputCurrentInputModeDidChangeNotification")
    public let primaryLanguage:String?
    public init(language:String?) { primaryLanguage=language }
    public static var activeInputModes=[UITextInputMode(language:Locale.current.identifier)]
    public static var current=activeInputModes.first {
        didSet { NotificationCenter.default.post(name:currentInputModeDidChangeNotification,object:current) }
    }
}
public extension UIResponder {
    var textInputMode:UITextInputMode? { UITextInputMode.current }
    static let keyboardWillShowNotification=Notification.Name("UIKeyboardWillShowNotification")
    static let keyboardDidShowNotification=Notification.Name("UIKeyboardDidShowNotification")
    static let keyboardWillHideNotification=Notification.Name("UIKeyboardWillHideNotification")
    static let keyboardDidHideNotification=Notification.Name("UIKeyboardDidHideNotification")
    static let keyboardWillChangeFrameNotification=Notification.Name("UIKeyboardWillChangeFrameNotification")
    static let keyboardDidChangeFrameNotification=Notification.Name("UIKeyboardDidChangeFrameNotification")
    static let keyboardAnimationCurveUserInfoKey="UIKeyboardAnimationCurveUserInfoKey"
    static let keyboardAnimationDurationUserInfoKey="UIKeyboardAnimationDurationUserInfoKey"
    static let keyboardFrameBeginUserInfoKey="UIKeyboardFrameBeginUserInfoKey"
    static let keyboardFrameEndUserInfoKey="UIKeyboardFrameEndUserInfoKey"
}
public extension UITextField {
    static let textDidEndEditingNotification=Notification.Name("UITextFieldTextDidEndEditingNotification")
    static let textDidBeginEditingNotification=Notification.Name("UITextFieldTextDidBeginEditingNotification")
    static let textDidChangeNotification=Notification.Name("UITextFieldTextDidChangeNotification")
}
public extension UITextView {
    static let textDidEndEditingNotification=Notification.Name("UITextViewTextDidEndEditingNotification")
    static let textDidBeginEditingNotification=Notification.Name("UITextViewTextDidBeginEditingNotification")
}
public extension UIApplication {
    @discardableResult func sendAction(_ action:Selector,to target:Any?,from sender:Any?,for event:UIEvent?)->Bool {
        if let target { return action.send(to:target as AnyObject,sender:sender,event:event) }
        var current:UIResponder?=UIResponder.current ?? keyWindow
        while let item=current {
            if action.send(to:item,sender:sender,event:event) { return true }
            current=item.next
        }
        return false
    }
    private static var keyboard=CGRect.zero
    func stKeyboardFrame(_ frame:CGRect,duration:TimeInterval=0.25,curve:UInt=7) {
        let old=Self.keyboard
        let info:[String:Any]=[UIResponder.keyboardFrameBeginUserInfoKey:old,
                               UIResponder.keyboardFrameEndUserInfoKey:frame,
                               UIResponder.keyboardAnimationDurationUserInfoKey:duration,
                               UIResponder.keyboardAnimationCurveUserInfoKey:curve]
        func post(_ name:Notification.Name) { NotificationCenter.default.post(name:name,object:nil,userInfo:info) }
        if old.isEmpty && !frame.isEmpty { post(UIResponder.keyboardWillShowNotification) }
        if !old.isEmpty && frame.isEmpty { post(UIResponder.keyboardWillHideNotification) }
        post(UIResponder.keyboardWillChangeFrameNotification)
        Self.keyboard=frame
        post(UIResponder.keyboardDidChangeFrameNotification)
        if old.isEmpty && !frame.isEmpty { post(UIResponder.keyboardDidShowNotification) }
        if !old.isEmpty && frame.isEmpty { post(UIResponder.keyboardDidHideNotification) }
    }
}

// Foundation on Linux does not expose NSObject's Objective-C KVC entry points.
// Only forward writes when the object has a bound implementation.
public protocol STKeyValueAccess:AnyObject {}
extension NSObject:STKeyValueAccess {}
public extension STKeyValueAccess {
    var accessibilityFrame:CGRect {
        if let view=self as? UIView { return view.convert(view.bounds,to:nil) }
        if let element=self as? UIAccessibilityElement { return element.accessibilityFrame }
        return .zero
    }
    func value(forKey key:String) -> Any? {
        if let layer=self as? CALayer { return layer.value(forKey:key) }
        if let animation=self as? CAAnimation { return animation.value(forKey:key) }
        #if ST_OBJC
        if let peer=self as? STObject { return try? peer.get(key) }
        #endif
        var mirror:Mirror?=Mirror(reflecting:self)
        while let current=mirror {
            if let item=current.children.first(where:{ $0.label==key }) { return item.value }
            mirror=current.superclassMirror
        }
        return nil
    }
    func setValue(_ value:Any?,forKey key:String) {
        if let layer=self as? CALayer { layer.setValue(value,forKey:key); return }
        if let animation=self as? CAAnimation { animation.setValue(value,forKey:key); return }
        #if ST_OBJC
        if let peer=self as? STObject { try? peer.set(key,value ?? NSNull()); return }
        #endif
        preconditionFailure("Unbound KVC setter: \(type(of:self)).\(key)")
    }
}

public extension NSValue {
    func getValue(_ buffer:UnsafeMutableRawPointer,size:Int) {
        var count=0
        _=NSGetSizeAndAlignment(objCType,&count,nil)
        precondition(size>=count)
        getValue(buffer)
    }
}
@discardableResult public func sysctlbyname(_ name:String,_ buffer:UnsafeMutableRawPointer?,_ length:UnsafeMutablePointer<Int>?,_ newValue:UnsafeMutableRawPointer?,_ newLength:Int)->Int32 {
    guard newValue==nil,newLength==0,let length else { return -1 }
    let count:UInt32
    switch name {
    case "hw.ncpu","hw.logicalcpu","hw.physicalcpu": count=UInt32(ProcessInfo.processInfo.activeProcessorCount)
    default:return -1
    }
    let available=length.pointee
    length.pointee=MemoryLayout<UInt32>.size
    if let buffer {
        guard available>=length.pointee else { return -1 }
        buffer.storeBytes(of:count,as:UInt32.self)
    }
    return 0
}

public protocol UICoordinateSpace:AnyObject {
    var bounds:CGRect { get }
    func convert(_ point:CGPoint,to other:UICoordinateSpace)->CGPoint
    func convert(_ point:CGPoint,from other:UICoordinateSpace)->CGPoint
    func convert(_ rect:CGRect,to other:UICoordinateSpace)->CGRect
    func convert(_ rect:CGRect,from other:UICoordinateSpace)->CGRect
}
extension UIScreen:UICoordinateSpace {
    public var coordinateSpace:UICoordinateSpace { self }
    public var fixedCoordinateSpace:UICoordinateSpace { self }
}
extension UIView:UICoordinateSpace {}
public extension UICoordinateSpace {
    private var matrixLayer:CALayer? { (self as? UIView)?.layer }
    func convert(_ point:CGPoint,to other:UICoordinateSpace)->CGPoint {
        let screen=matrixLayer?.convert(point,to:nil) ?? point
        return other.matrixLayer?.convert(screen,from:nil) ?? screen
    }
    func convert(_ point:CGPoint,from other:UICoordinateSpace)->CGPoint { other.convert(point,to:self) }
    func convert(_ rect:CGRect,to other:UICoordinateSpace)->CGRect {
        let screen=matrixLayer?.convert(rect,to:nil) ?? rect
        return other.matrixLayer?.convert(screen,from:nil) ?? screen
    }
    func convert(_ rect:CGRect,from other:UICoordinateSpace)->CGRect { other.convert(rect,to:self) }
}
public func stObjectEqual(_ left:AnyObject,_ right:AnyObject?)->Bool {
    if left===right { return true }
    if let object=left as? NSObject { return object.isEqual(right) }
    return false
}
