import Foundation
import CoreGraphics

public struct CAMediaTimingFunctionName: RawRepresentable, Hashable {
    public let rawValue:String
    public init(rawValue:String) { self.rawValue=rawValue }
    public static let linear = Self(rawValue:"linear")
    public static let easeIn = Self(rawValue:"easeIn")
    public static let easeOut = Self(rawValue:"easeOut")
    public static let easeInEaseOut = Self(rawValue:"easeInEaseOut")
    public static let `default` = Self(rawValue:"default")
}

public final class CAMediaTimingFunction {
    let a,b,c,d: Double
    public init(controlPoints a:Float,_ b:Float,_ c:Float,_ d:Float) {
        self.a=Double(a); self.b=Double(b); self.c=Double(c); self.d=Double(d)
    }
    public convenience init(name:CAMediaTimingFunctionName) {
        switch name {
        case .linear: self.init(controlPoints:0,0,1,1)
        case .easeIn: self.init(controlPoints:0.42,0,1,1)
        case .easeOut: self.init(controlPoints:0,0,0.58,1)
        case .easeInEaseOut: self.init(controlPoints:0.42,0,0.58,1)
        default: self.init(controlPoints:0.25,0.1,0.25,1)
        }
    }
    public func getControlPoint(at index:Int,values:UnsafeMutablePointer<Float>) {
        let p:[(Double,Double)] = [(0,0),(a,b),(c,d),(1,1)]
        values[0]=Float(p[index].0); values[1]=Float(p[index].1)
    }
    func solve(_ x:Double) -> Double {
        if x <= 0 || x >= 1 || (a == b && c == d) { return x }
        func bezier(_ t:Double,_ p:Double,_ q:Double) -> Double {
            let r = 1-t
            return t*(3*r*(r*p+t*q)+t*t)
        }
        var lo=0.0, hi=1.0
        for _ in 0..<32 {
            let t = (lo+hi)*0.5
            if bezier(t,a,c) < x { lo=t } else { hi=t }
        }
        return bezier((lo+hi)/2,b,d)
    }
}

public enum CAMediaTimingFillMode:String { case removed, forwards, backwards, both }
public enum CAAnimationCalculationMode:String { case linear, discrete, paced, cubic, cubicPaced }
public enum CAAnimationRotationMode:String { case auto, autoReverse }
public protocol CAAnimationDelegate:AnyObject {
    func animationDidStart(_ anim:CAAnimation)
    func animationDidStop(_ anim:CAAnimation,finished flag:Bool)
}
public extension CAAnimationDelegate {
    func animationDidStart(_ anim:CAAnimation) {}
    func animationDidStop(_ anim:CAAnimation,finished flag:Bool) {}
}
public protocol CAAction { func run(forKey event:String,object:Any,arguments:[AnyHashable:Any]?) }
extension NSNull:CAAction {
    public func run(forKey event:String,object:Any,arguments:[AnyHashable:Any]?) {}
}

open class CAAnimation:NSObject, CAAction, NSCopying {
    public var delegate:CAAnimationDelegate?
    public var duration:Double = 0
    public var beginTime:Double = 0
    public var timeOffset:Double = 0
    public var repeatCount:Float = 0
    public var repeatDuration:Double = 0
    public var speed:Float = 1
    public var autoreverses = false
    public var isRemovedOnCompletion = true
    public var fillMode:CAMediaTimingFillMode = .removed
    public var timingFunction:CAMediaTimingFunction?
    public var preferredFrameRateRange = CAFrameRateRange.default
    private var metadata = [String:Any]()
    public func setValue(_ value:Any?,forKey key:String) { metadata[key] = value }
    public func value(forKey key:String) -> Any? { metadata[key] }
    public func run(forKey event:String, object:Any, arguments:[AnyHashable:Any]?) {
        (object as? CALayer)?.add(self,forKey:event)
    }
    public func copy(with zone:NSZone? = nil) -> Any {
        let out:CAAnimation
        switch self {
        case let g as CAAnimationGroup:
            let v=CAAnimationGroup()
            v.animations = g.animations?.map { $0.copy() as! CAAnimation }
            out=v
        case let s as CASpringAnimation:
            let v=CASpringAnimation(keyPath:s.keyPath)
            v.mass=s.mass; v.stiffness=s.stiffness; v.damping=s.damping
            v.allowsOverdamping=s.allowsOverdamping; v.initialVelocity=s.initialVelocity
            out=v
        case let k as CAKeyframeAnimation:
            let v=CAKeyframeAnimation(keyPath:k.keyPath)
            v.keyTimes=k.keyTimes; v.values=k.values; v.calculationMode=k.calculationMode
            v.timingFunctions=k.timingFunctions; v.path=k.path; v.rotationMode=k.rotationMode
            out=v
        case let a as CABasicAnimation: out=CABasicAnimation(keyPath:a.keyPath)
        case let a as CAPropertyAnimation: out=CAPropertyAnimation(keyPath:a.keyPath)
        default: out=CAAnimation()
        }
        if let a=self as? CABasicAnimation, let b=out as? CABasicAnimation {
            b.fromValue=a.fromValue; b.toValue=a.toValue; b.byValue=a.byValue
        }
        if let a=self as? CAPropertyAnimation, let b=out as? CAPropertyAnimation {
            b.isAdditive=a.isAdditive; b.isCumulative=a.isCumulative; b.valueFunction=a.valueFunction
        }
        out.delegate=delegate; out.duration=duration; out.beginTime=beginTime
        out.timeOffset=timeOffset; out.repeatCount=repeatCount; out.repeatDuration=repeatDuration
        out.speed=speed; out.autoreverses=autoreverses
        out.isRemovedOnCompletion=isRemovedOnCompletion; out.fillMode=fillMode
        out.timingFunction=timingFunction; out.preferredFrameRateRange=preferredFrameRateRange
        out.metadata=metadata
        #if ST_OBJC
        out.stForeign=stForeign
        #endif
        return out
    }
    #if ST_OBJC
    var stForeign:STObject?
    public var handle:UnsafeMutableRawPointer {
        if stForeign == nil { stForeign=STObject(String(describing:type(of:self))) }
        let target=stForeign!
        try? target.set("duration",duration)
        if let s=self as? CASpringAnimation {
            try? target.set("stiffness",Double(s.stiffness)); try? target.set("mass",Double(s.mass))
            try? target.set("damping",Double(s.damping)); try? target.set("initialVelocity",Double(s.initialVelocity))
            try? target.set("allowsOverdamping",s.allowsOverdamping)
        }
        return target.handle
    }
    public static func stBridge(_ retained:UnsafeMutableRawPointer?) -> CAAnimation {
        let foreign=STObject(retained:retained)
        func number(_ key:String,_ fallback:Double=0) -> Double {
            (try? foreign.get(key) as? NSNumber)?.doubleValue ?? fallback
        }
        let path=(try? foreign.get("keyPath")) as? String
        let actual:CAAnimation
        if let _ = try? foreign.get("stiffness") {
            let a=CASpringAnimation(keyPath:path)
            a.mass=CGFloat(number("mass",1)); a.damping=CGFloat(number("damping",10))
            a.stiffness=CGFloat(number("stiffness",100)); a.initialVelocity=CGFloat(number("initialVelocity"))
            a.allowsOverdamping=number("allowsOverdamping") != 0
            actual=a
        } else {
            actual=CABasicAnimation(keyPath:path)
        }
        actual.stForeign=foreign
        actual.duration=number("duration")
        actual.beginTime=number("beginTime")
        actual.speed=Float(number("speed",1))
        actual.repeatCount=Float(number("repeatCount"))
        actual.timeOffset=number("timeOffset")
        actual.autoreverses=number("autoreverses") != 0
        actual.isRemovedOnCompletion=number("removedOnCompletion",1) != 0
        actual.fillMode=CAMediaTimingFillMode(rawValue: ((try? foreign.get("fillMode")) as? String) ?? "") ?? .removed
        return actual
    }
    public func get(_ key:String) throws -> Any {
        _=handle
        return try stForeign!.get(key)
    }
    #endif

    var activeDuration:Double {
        let cycle=duration*(autoreverses ? 2 : 1)
        if repeatDuration > 0 { return repeatDuration }
        return cycle*(repeatCount > 0 ? Double(repeatCount) : 1)
    }
    func sample(time:Double) -> Double? {
        var t=time*Double(speed)+timeOffset
        if t < 0 {
            guard fillMode == .backwards || fillMode == .both else { return nil }
            t=0
        }
        if t >= activeDuration {
            guard fillMode == .forwards || fillMode == .both else { return nil }
            t=activeDuration
        }
        if duration <= 0 { return 1 }
        let cycle = duration*(autoreverses ? 2 : 1)
        var u=t.truncatingRemainder(dividingBy:cycle)/duration
        if t == activeDuration && abs(u) < 1e-10 { u=autoreverses ? 0 : 1 }
        if u > 1 { u=2-u }
        return timingFunction?.solve(u) ?? u
    }
}

open class CAAnimationGroup:CAAnimation { public var animations:[CAAnimation]? }
open class CAPropertyAnimation:CAAnimation {
    public var keyPath:String?
    public var valueFunction:CAValueFunction?
    public var isAdditive=false
    public var isCumulative=false
    public override init() { super.init() }
    public init(keyPath:String?) { self.keyPath=keyPath; super.init() }
}
open class CABasicAnimation:CAPropertyAnimation {
    public var fromValue:Any?
    public var toValue:Any?
    public var byValue:Any?
}
open class CAKeyframeAnimation:CAPropertyAnimation {
    public var values:[Any]?
    public var keyTimes:[NSNumber]?
    public var path:CGPath?
    public var timingFunctions:[CAMediaTimingFunction]?
    public var calculationMode:CAAnimationCalculationMode = .linear
    public var rotationMode:CAAnimationRotationMode?
}
open class CASpringAnimation:CABasicAnimation {
    public var damping:CGFloat=10
    public var mass:CGFloat=1
    public var stiffness:CGFloat=100
    public var initialVelocity:CGFloat=0
    public var allowsOverdamping=false
    public var settlingDuration:Double {
        let w = sqrt(stiffness/mass)
        var a=damping/(2*mass)
        guard a > 0 && w > 0 else { return .infinity }
        if a > w { a = allowsOverdamping ? a-sqrt(a*a-w*w) : w }
        return Double(log(1000 as CGFloat)/a)
    }
    func displacement(_ input:Double) -> Double {
        let t=max(0,input)*duration, w2=Double(stiffness/mass), v=Double(initialVelocity)
        var a=Double(damping/(2*mass))
        if !allowsOverdamping { a=min(a,sqrt(w2)) }
        let delta=w2-a*a
        if abs(delta)<1e-8 { return 1-exp(-a*t)*(1+(a-v)*t) }
        if delta>0 {
            let w=sqrt(delta)
            return 1-exp(-a*t)*(cos(w*t)+(a-v)/w*sin(w*t))
        }
        let b=sqrt(-delta), c=(a+b-v)/(2*b)
        return 1-c*exp((-a+b)*t)-(1-c)*exp((-a-b)*t)
    }
}

public enum CAValueFunctionName:String {
    case rotateX,rotateY,rotateZ,scaleX,scaleY,scaleZ,translateX,translateY,translateZ,scale,translate
    var keyPath:String {
        let axis=String(rawValue.suffix(1)).lowercased()
        if rawValue.hasPrefix("rotate") { return "transform.rotation."+axis }
        if rawValue.hasPrefix("translate") { return self == .translate ? "transform.translation":"transform.translation."+axis }
        return self == .scale ? "transform.scale":"transform.scale."+axis
    }
}
public final class CAValueFunction:NSObject {
    public let name:CAValueFunctionName
    public init(name:CAValueFunctionName) { self.name=name }
}
