import Foundation

// An unbound method reference remains checked by the Swift compiler. A selector
// does not retain its receiver. Storage belongs to the API taking the selector.
public struct Selector:Hashable, ExpressibleByStringLiteral {
    public let name:String
    private let invoke:((AnyObject,Any?,Any?) -> Bool)?
    public static func ==(a:Self,b:Self) -> Bool { a.name==b.name }
    public func hash(into hasher:inout Hasher) { hasher.combine(name) }
    public init(_ name:String) { self.name=name; invoke=nil }
    public init(stringLiteral value:String) { self.init(value) }
    public init<T:AnyObject>(_ name:String,_ action:@escaping (T)->()->Void) {
        self.name=name
        invoke={ target,_,_ in
            guard let t=target as? T else { return false }
            action(t)(); return true
        }
    }
    public init<T:AnyObject,S>(_ name:String,_ action:@escaping (T)->(S)->Void) {
        self.name=name+":"
        invoke={ target,sender,_ in
            guard let t=target as? T, let s=sender as? S else { return false }
            action(t)(s); return true
        }
    }
    public init<T:AnyObject,S,E>(_ name:String,_ action:@escaping (T)->(S,E)->Void) {
        self.name=name+"::"
        invoke={ target,sender,event in
            guard let t=target as? T, let s=sender as? S, let e=event as? E else { return false }
            action(t)(s,e); return true
        }
    }
    @discardableResult public func send(to target:AnyObject?,sender:Any?=nil,event:Any?=nil) -> Bool {
        guard let target else { return false }
        return invoke?(target,sender,event) ?? false
    }
}
public func NSStringFromSelector(_ selector:Selector)->String { selector.name }
public func NSSelectorFromString(_ name:String)->Selector { Selector(name) }

public final class STTarget {
    public weak var target:AnyObject?
    public let action:Selector
    public init(_ target:Any?,_ action:Selector) {
        self.target=target as AnyObject?
        self.action=action
    }
    public func matches(_ object:Any?,_ selector:Selector?) -> Bool {
        (object == nil || target === object as AnyObject?) && (selector == nil || action==selector)
    }
    public func send(_ sender:Any?,event:Any?=nil) { action.send(to:target,sender:sender,event:event) }
}
public extension CADisplayLink {
    convenience init(target:Any,selector:Selector) {
        let receiver=target as AnyObject
        self.init { link in selector.send(to:receiver,sender:link) }
    }
    func remove(from runloop:RunLoop,forMode mode:RunLoop.Mode) { invalidate() }
}
public extension UIGestureRecognizer {
    func addTarget(_ target:Any,action:Selector) { targets.append(STTarget(target,action)) }
    func removeTarget(_ target:Any?,action:Selector?) { targets.removeAll { $0.matches(target,action) } }
}

final class STTimerTarget:@unchecked Sendable {
    let receiver:AnyObject
    let selector:Selector
    let info:Any?
    init(_ target:Any,_ selector:Selector,_ info:Any?) {
        self.receiver=target as AnyObject; self.selector=selector; self.info=info
    }
}
private final class STClockTimer {
    weak var timer:Timer?
    var next:Double
    let repeats:Bool, interval:Double
    init(_ timer:Timer,_ interval:Double,_ repeats:Bool) {
        self.timer=timer; self.repeats=repeats; self.interval=max(1.0/60,interval)
        next=CACurrentMediaTime()+self.interval
    }
    func tick() {
        guard let timer,timer.isValid,next<=CACurrentMediaTime()+1e-10 else { return }
        next+=interval
        timer.fire()
        if !repeats { timer.invalidate() }
    }
}
private var scheduled=[STClockTimer]()
func stAdvanceTimers() {
    for tick in scheduled { tick.tick() }
    scheduled.removeAll { $0.timer?.isValid != true }
}
public extension Timer {
    convenience init(timeInterval:TimeInterval,target:Any,selector:Selector,userInfo:Any?,repeats:Bool) {
        let callback=STTimerTarget(target,selector,userInfo)
        self.init(fire:.distantFuture,interval:timeInterval,repeats:repeats) { timer in
            callback.selector.send(to:callback.receiver,sender:timer)
        }
        scheduled.append(STClockTimer(self,timeInterval,repeats))
    }
    static func scheduledTimer(timeInterval:TimeInterval,target:Any,selector:Selector,userInfo:Any?,repeats:Bool) -> Timer {
        let timer=Timer(timeInterval:timeInterval,target:target,selector:selector,userInfo:userInfo,repeats:repeats)
        RunLoop.current.add(timer,forMode:.default)
        return timer
    }
}
private final class STNotificationTarget:@unchecked Sendable {
    weak var receiver:AnyObject?
    let selector:Selector
    weak var center:NotificationCenter?
    var observer:NSObjectProtocol?
    init(_ receiver:AnyObject,_ selector:Selector) { self.receiver=receiver; self.selector=selector }
    func receive(_ note:Notification) {
        if let receiver { selector.send(to:receiver,sender:note) }
        else if let observer { center?.removeObserver(observer); self.observer=nil }
    }
}
public extension NotificationCenter {
    func addObserver(_ receiver:Any,selector:Selector,name:Notification.Name?,object:Any?) {
        let proxy=STNotificationTarget(receiver as AnyObject,selector)
        proxy.center=self
        proxy.observer=addObserver(forName:name,object:object,queue:nil) { proxy.receive($0) }
    }
}
