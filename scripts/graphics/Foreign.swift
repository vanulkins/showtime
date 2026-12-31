#if ST_OBJC
import Foundation
import STBridge

private final class STClosure {
    let run:(Double,Double)->Double
    init(_ body:@escaping (Double,Double)->Double) { run=body }
}

// The C side consumes the retained context once, even when the block is
// copied by the recipient. The last Objective-C owner releases the Swift closure.
public func stCallback(_ body:((Double,Double)->Double)?) -> STCallback {
    guard let body else { return STCallback() }
    let pointer=Unmanaged.passRetained(STClosure(body)).toOpaque()
    return STCallback(context:pointer,call:{ raw,x,y in
        Unmanaged<STClosure>.fromOpaque(raw!).takeUnretainedValue().run(x,y)
    },stringCall:nil,drop:{ raw in Unmanaged<STClosure>.fromOpaque(raw!).release() })
}

private final class STStringClosure {
    let run:(String?,Bool)->Void
    init(_ body:@escaping (String?,Bool)->Void) { run=body }
}
public func stStringCallback(_ body:@escaping (String?,Bool)->Void)->STCallback {
    let pointer=Unmanaged.passRetained(STStringClosure(body)).toOpaque()
    return STCallback(context:pointer,call:nil,stringCall:{ raw,text,flag in
        let closure=Unmanaged<STStringClosure>.fromOpaque(raw!).takeUnretainedValue()
        closure.run(text.map { String(cString:$0) },flag != 0)
    },drop:{ raw in Unmanaged<STStringClosure>.fromOpaque(raw!).release() })
}

public protocol STNativeProviding:AnyObject {
    var stNativeHandle:UnsafeMutableRawPointer { get }
    func stReadNative()
}
extension UIView:STNativeProviding {}
extension CALayer:STNativeProviding {}
extension UIViewController:STNativeProviding {
    public var stNativeHandle:UnsafeMutableRawPointer {
        if nativeController == nil {
            nativeController=STObject(self is UINavigationController ? "UINavigationController" : "UIViewController")
        }
        return nativeController!.handle
    }
    public func stReadNative() {}
}
extension STObject:STNativeProviding {
    public var stNativeHandle:UnsafeMutableRawPointer { handle }
    public func stReadNative() {}
}

// A Swift view is exported lazily. Its Objective-C peer owns its layer and
// can be handed back by another method without losing Swift identity.
private final class STWeakView {
    weak var value:UIView?
    init(_ view:UIView) { value=view }
}
private var exportedViews:[UnsafeMutableRawPointer:STWeakView] = [:]
private let exportedLock=NSRecursiveLock()

extension UIView {
    private func registerNativeView(_ object:STObject) {
        exportedLock.lock()
        defer { exportedLock.unlock() }
        if exportedViews.count >= 128 && exportedViews.count.isMultiple(of:64) {
            exportedViews=exportedViews.filter { $0.value.value != nil }
        }
        exportedViews[object.handle]=STWeakView(self)
        stNativePeerView=object
        layer.nativeLayer=STObject(retained:st_view_layer(object.handle))
    }
    public func stBindNative(_ object:STObject) {
        registerNativeView(object)
        stReadNative()
    }
    public static func stNativeView(_ object:STObject) -> UIView {
        exportedLock.lock()
        defer { exportedLock.unlock() }
        if let result=exportedViews[object.handle]?.value {
            result.stReadNative()
            return result
        }
        let view=UIView()
        view.stBindNative(object)
        return view
    }
    public var stNativeHandle:UnsafeMutableRawPointer {
        if stNativePeerView == nil {
            let name:String
            switch self {
            case is UITextView: name="UITextView"
            case is UIScrollView: name="UIScrollView"
            case is UIWindow: name="UIWindow"
            case is UIButton: name="UIButton"
            case is UIControl: name="UIControl"
            default: name="UIView"
            }
            registerNativeView(STObject(name))
        }
        let peer=stNativePeerView!
        var values:[Double]=[Double(frame.origin.x),Double(frame.origin.y),Double(frame.width),Double(frame.height),
            Double(bounds.origin.x),Double(bounds.origin.y),Double(alpha),isHidden ? 1:0,clipsToBounds ? 1:0,isUserInteractionEnabled ? 1:0]
        st_view_geometry(peer.handle,&values,1)
        _=layer.stNativeHandle
        return peer.handle
    }
    public func stReadNative() {
        guard let peer=stNativePeerView else { return }
        var values=[Double](repeating:0,count:10)
        st_view_geometry(peer.handle,&values,0)
        let rect=CGRect(x:values[0],y:values[1],width:values[2],height:values[3])
        if frame != rect { frame=rect }
        let origin=CGPoint(x:values[4],y:values[5])
        if bounds.origin != origin { bounds.origin=origin }
        alpha=CGFloat(values[6])
        isHidden=values[7] != 0
        clipsToBounds=values[8] != 0
        isUserInteractionEnabled=values[9] != 0
        layer.stReadNative()
    }
}

extension CALayer {
    public var stNativeHandle:UnsafeMutableRawPointer {
        if nativeLayer == nil { nativeLayer=STObject("CALayer") }
        let peer=nativeLayer!
        var values:[Double]=[Double(cornerRadius),Double(borderWidth),masksToBounds ? 1:0,cornerCurve == .continuous ? 1:0]
        st_layer_geometry(peer.handle,&values,1)
        return peer.handle
    }
    public func stReadNative() {
        guard let peer=nativeLayer else { return }
        var values=[Double](repeating:0,count:4)
        st_layer_geometry(peer.handle,&values,0)
        cornerRadius=CGFloat(values[0])
        borderWidth=CGFloat(values[1])
        masksToBounds=values[2] != 0
        cornerCurve=values[3] != 0 ? .continuous:.circular
    }
}

public extension UIBlurEffect {
    convenience init(stNative:STObject) {
        let raw=(try? stNative.get("style") as? NSNumber)?.intValue
        self.init(style:Style(rawValue:raw ?? 4) ?? .regular)
    }
}
#endif

#if ST_OBJC
// Resolve method signatures in the receiver's runtime, never reinterpret an IMP
// or a Swift reference as the other runtime's object pointer.
public struct STObjectiveClass {
    let name:String
    public init?(_ name:String) {
        guard st_known_class(name) != 0 else { return nil }
        self.name=name
    }
    public func method(for action:Selector)->STObjectFactory? {
        guard st_object_factory(name,action.name) != 0 else { return nil }
        return STObjectFactory(name:name,action:action)
    }
}
public struct STObjectFactory {
    let name:String
    let action:Selector
}
public func stObjectFactory(_ method:STObjectFactory)->(Any?,Selector,Any?)->NSObject {
    return { target,selector,value in
        precondition((target as? STObjectiveClass)?.name==method.name && selector==method.action)
        let object=value as? STNativeProviding
        let text=value as? String
        precondition(value==nil || object != nil || text != nil)
        let result=st_call_object_factory(method.name,selector.name,object?.stNativeHandle,text)
        return STObject(retained:result)
    }
}
#endif

#if ST_OBJC
extension NSString {
    public func appendingFormat(_ format:String,_ arguments:CVarArg...) -> String {
        (self as String) + String(format:format,arguments:arguments)
    }
}

public func stClassReference(_ name:String) -> NSObject? {
    guard let pointer=st_class_object(name) else { return nil }
    return STObject(retained:pointer)
}

private protocol STOptionalValue { var stNil:Bool { get } }
extension Optional:STOptionalValue { fileprivate var stNil:Bool { self == nil } }

public final class STNativeArgument {
    private var memory:UnsafeMutableRawPointer?
    private var owner:AnyObject?
    fileprivate var bytes=STInvocationArgument()
    public init<T>(_ value:T) {
        if let text=value as? String {
            let buffer=Array(text.utf8)
            memory = .allocate(byteCount:max(1,buffer.count),alignment:1)
            if !buffer.isEmpty {
                buffer.withUnsafeBytes { memory!.copyMemory(from:$0.baseAddress!,byteCount:buffer.count) }
            }
            bytes=STInvocationArgument(value:UnsafeRawPointer(memory!),count:UInt(buffer.count),kind:2)
        } else if let object=value as? STNativeProviding {
            owner=object
            bytes=STInvocationArgument(value:UnsafeRawPointer(object.stNativeHandle),count:0,kind:1)
        } else if _isPOD(T.self) {
            let count=MemoryLayout<T>.size
            memory = .allocate(byteCount:max(1,count),alignment:MemoryLayout<T>.alignment)
            memory!.storeBytes(of:value,as:T.self)
            bytes=STInvocationArgument(value:UnsafeRawPointer(memory!),count:UInt(count),kind:0)
        } else if (value as? STOptionalValue)?.stNil == true {
            bytes=STInvocationArgument(value:nil,count:0,kind:1)
        } else { preconditionFailure("Unsupported method parameter \(T.self)") }
    }
    deinit { memory?.deallocate() }
}

public struct STNativeMethod {
    let name:String
    public func call<T>(_ target:AnyObject,_ selector:Selector,_ arguments:[STNativeArgument],as type:T.Type) -> T {
        guard name==selector.name,let receiver=target as? STNativeProviding else {
            preconditionFailure("Invalid native target for \(name)")
        }
        let pointer=receiver.stNativeHandle
        let object = type == NSObject.self || type == Optional<NSObject>.self
        precondition(object || _isPOD(T.self),"Unsupported native result \(type)")
        let count=object ? MemoryLayout<UnsafeMutableRawPointer?>.stride : MemoryLayout<T>.size
        let output=UnsafeMutableRawPointer.allocate(byteCount:max(count,1),alignment:max(8,MemoryLayout<T>.alignment))
        defer { output.deallocate() }
        let values=arguments.map(\.bytes)
        let success=withExtendedLifetime(arguments) {
            st_method_invoke(pointer,name,values,UInt(values.count),output,UInt(count),object ? 1:0)
        }
        precondition(success != 0,"Objective-C method signature mismatch for \(name)")
        receiver.stReadNative()
        if object {
            let returned=output.load(as:UnsafeMutableRawPointer?.self)
            let result:NSObject?=returned.map { STObject(retained:$0) }
            return result as! T
        }
        if type == Void.self { return () as! T }
        return output.load(as:T.self)
    }
}

extension NSObject {
    public func method(for action:Selector) -> STNativeMethod? {
        guard let receiver=self as? STNativeProviding,
              st_method_exists(receiver.stNativeHandle,action.name) != 0 else { return nil }
        return STNativeMethod(name:action.name)
    }
}
#endif
