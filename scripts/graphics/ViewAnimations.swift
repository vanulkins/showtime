import Foundation
import CoreGraphics

// Record first values for properties touched inside an animation block.
// Only the model changes synchronously. Presentation and completions use STClock.
final class STViewAnimations {
    static var current:STViewAnimations?
    static var enabled=true
    let duration:Double
    let options:UIView.AnimationOptions
    private var changed:[ObjectIdentifier:(CALayer,[String:Any])]=[:]
    init(_ duration:Double,_ options:UIView.AnimationOptions) { self.duration=duration; self.options=options }
    static func capture(_ layer:CALayer,_ key:String) {
        guard let group=current, enabled, layer.stView != nil, !CATransaction.disableActions() else { return }
        let id=ObjectIdentifier(layer)
        if group.changed[id]?.1[key] != nil { return }
        let before=group.options.contains(.beginFromCurrentState) ? layer.stPresentation():layer
        guard let value=before.value(forKey:key) ?? (key.hasSuffix("Color") ? CGColor(gray:0,alpha:0) : nil) else { return }
        if group.changed[id] == nil { group.changed[id]=(layer,[:]) }
        group.changed[id]!.1[key]=value
    }
    func commit(_ delay:Double,_ damping:CGFloat?,_ velocity:CGFloat) {
        let curves:[CAMediaTimingFunctionName]=[.easeInEaseOut,.easeIn,.easeOut,.linear]
        let timing=CAMediaTimingFunction(name:curves[Int(options.rawValue>>16)&3])
        for (layer,items) in changed.values {
            for (key,before) in items {
                let after:Any?=layer.value(forKey:key) ?? (key.hasSuffix("Color") ? CGColor(gray:0,alpha:0) : nil)
                guard let after,stValues(before) != stValues(after) else { continue }
                let animation:CABasicAnimation
                if let damping {
                    let spring=CASpringAnimation(keyPath:key)
                    let omega=CGFloat(6.91/max(0.001,duration))/max(0.1,damping)
                    spring.stiffness=omega*omega
                    spring.damping=2*omega*damping
                    spring.initialVelocity=velocity
                    animation=spring
                } else {
                    animation=CABasicAnimation(keyPath:key)
                    animation.timingFunction=timing
                }
                animation.fromValue=before
                animation.toValue=after
                animation.duration=duration
                animation.autoreverses=options.contains(.autoreverse)
                if options.contains(.repeat) { animation.repeatCount = .infinity }
                if delay>0 { animation.beginTime=layer.localTime+delay; animation.fillMode = .backwards }
                layer.add(animation,forKey:key)
            }
        }
    }
}

public extension UIView {
    struct AnimationOptions:OptionSet {
        public let rawValue:UInt
        public init(rawValue:UInt) { self.rawValue=rawValue }
        public static let layoutSubviews=Self(rawValue:1)
        public static let allowUserInteraction=Self(rawValue:2)
        public static let beginFromCurrentState=Self(rawValue:4)
        public static let `repeat`=Self(rawValue:8)
        public static let autoreverse=Self(rawValue:16)
        public static let overrideInheritedDuration=Self(rawValue:32)
        public static let overrideInheritedCurve=Self(rawValue:64)
        public static let allowAnimatedContent=Self(rawValue:128)
        public static let showHideTransitionViews=Self(rawValue:256)
        public static let overrideInheritedOptions=Self(rawValue:512)
        public static let curveEaseInOut:Self=[]
        public static let curveEaseIn=Self(rawValue:1<<16)
        public static let curveEaseOut=Self(rawValue:2<<16)
        public static let curveLinear=Self(rawValue:3<<16)
        public static let transitionCrossDissolve=Self(rawValue:5<<20)
    }
    enum AnimationCurve:Int { case easeInOut,easeIn,easeOut,linear }
    static var inheritedAnimationDuration:TimeInterval { STViewAnimations.current?.duration ?? 0 }
    static var areAnimationsEnabled:Bool { STViewAnimations.enabled }
    static func setAnimationsEnabled(_ enabled:Bool) { STViewAnimations.enabled=enabled }
    static func performWithoutAnimation(_ changes:()->Void) {
        let enabled=STViewAnimations.enabled
        STViewAnimations.enabled=false
        defer { STViewAnimations.enabled=enabled }
        changes()
    }
    static func animate(withDuration duration:TimeInterval,delay:TimeInterval=0,options:AnimationOptions=[],animations:()->Void,completion:((Bool)->Void)?=nil) {
        animateBlock(duration,delay,nil,0,options,animations,completion)
    }
    static func animate(withDuration duration:TimeInterval,delay:TimeInterval,usingSpringWithDamping damping:CGFloat,initialSpringVelocity velocity:CGFloat,options:AnimationOptions=[],animations:()->Void,completion:((Bool)->Void)?=nil) {
        animateBlock(duration,delay,damping,velocity,options,animations,completion)
    }
    private static func animateBlock(_ duration:TimeInterval,_ delay:TimeInterval,_ damping:CGFloat?,_ velocity:CGFloat,_ options:AnimationOptions,_ animations:()->Void,_ completion:((Bool)->Void)?) {
        guard duration>0,areAnimationsEnabled else { performWithoutAnimation(animations); completion?(true); return }
        let parent=STViewAnimations.current
        let group=STViewAnimations(duration,options)
        CATransaction.begin()
        CATransaction.setAnimationDuration(duration)
        CATransaction.setCompletionBlock { completion?(true) }
        STViewAnimations.current=group
        animations()
        STViewAnimations.current=nil
        group.commit(delay,damping,velocity)
        STViewAnimations.current=parent
        CATransaction.commit()
    }
}

public extension UIView {
    static func transition(with view:UIView,duration:TimeInterval,options:AnimationOptions=[],animations:(()->Void)?,completion:((Bool)->Void)?=nil) {
        guard options.contains(.transitionCrossDissolve),
              let old=view.snapshotView(afterScreenUpdates:false) else {
            animate(withDuration:duration,options:options,animations:{ animations?() },completion:completion)
            return
        }
        animations?()
        old.frame=view.bounds
        view.addSubview(old)
        animate(withDuration:duration,options:options,animations:{ old.alpha=0 },completion:{ finished in
            old.removeFromSuperview()
            completion?(finished)
        })
    }
}
