import Foundation

public struct UIKeyModifierFlags:OptionSet,Hashable {
    public let rawValue:UInt
    public init(rawValue:UInt) { self.rawValue=rawValue }
    public static let alphaShift=Self(rawValue:1<<16)
    public static let shift=Self(rawValue:1<<17)
    public static let control=Self(rawValue:1<<18)
    public static let alternate=Self(rawValue:1<<19)
    public static let command=Self(rawValue:1<<20)
    public static let numericPad=Self(rawValue:1<<21)
}
open class UIKeyCommand:NSObject {
    public let input:String!
    public let modifierFlags:UIKeyModifierFlags
    public let action:Selector
    public var discoverabilityTitle:String?
    public var wantsPriorityOverSystemBehavior=false
    public var allowsAutomaticMirroring=true
    public var allowsAutomaticLocalization=true
    public static let inputEscape="\u{1B}"
    public static let inputUpArrow="UIKeyInputUpArrow"
    public static let inputDownArrow="UIKeyInputDownArrow"
    public static let inputLeftArrow="UIKeyInputLeftArrow"
    public static let inputRightArrow="UIKeyInputRightArrow"
    public init(input:String,modifierFlags:UIKeyModifierFlags,action:Selector) {
        self.input=input
        self.modifierFlags=modifierFlags
        self.action=action
    }
}
open class UIPress:NSObject {
    public enum Phase:Int { case began,changed,stationary,ended,cancelled }
    public enum PressType:Int { case upArrow,downArrow,leftArrow,rightArrow,select,menu,playPause }
    public var type:PressType = .select
    public var phase:Phase = .began
}
public extension UIResponder {
    @discardableResult func stKey(_ input:String,modifiers:UIKeyModifierFlags=[]) -> Bool {
        if let key=keyCommands?.first(where: { $0.input==input && $0.modifierFlags==modifiers }),
           key.action.send(to:self,sender:key) { return true }
        return next?.stKey(input,modifiers:modifiers) ?? false
    }
}

public protocol UIInteraction:AnyObject {
    var view:UIView? { get }
    func willMove(to view:UIView?)
    func didMove(to view:UIView?)
}
public extension UIView {
    func addInteraction(_ interaction:UIInteraction) {
        if interaction.view === self { return }
        interaction.view?.removeInteraction(interaction)
        interaction.willMove(to:self)
        interactions.append(interaction)
        interaction.didMove(to:self)
    }
    func removeInteraction(_ interaction:UIInteraction) {
        if !interactions.contains(where: { $0 === interaction }) { return }
        interaction.willMove(to:nil)
        interactions.removeAll { $0 === interaction }
        interaction.didMove(to:nil)
    }
}
public class UITargetedPreview:NSObject {
    public let view:UIView
    public var size:CGSize { view.bounds.size }
    public init(view:UIView) { self.view=view }
}
public enum UIPointerShape {
    case roundedRect(CGRect,radius:CGFloat)
    case path(UIBezierPath)
    case verticalBeam(length:CGFloat)
    case horizontalBeam(length:CGFloat)
    public static let defaultCornerRadius:CGFloat=8
}
public enum UIPointerEffect {
    public enum TintMode { case automatic,none,overlay,underlay }
    case highlight(UITargetedPreview)
    case lift(UITargetedPreview)
    case hover(UITargetedPreview,preferredTintMode:TintMode,prefersShadow:Bool,prefersScaledContent:Bool)
}
public struct UIAxis:OptionSet {
    public let rawValue:Int
    public init(rawValue:Int) { self.rawValue=rawValue }
    public static let horizontal=Self(rawValue:1)
    public static let vertical=Self(rawValue:2)
}
public struct UIPointerStyle {
    public let effect:UIPointerEffect?
    public let shape:UIPointerShape?
    public var constrainedAxes:UIAxis=[]
    public init(effect:UIPointerEffect,shape:UIPointerShape?=nil) { self.effect=effect; self.shape=shape }
    public init(shape:UIPointerShape,constrainedAxes:UIAxis=[]) { self.effect=nil; self.shape=shape; self.constrainedAxes=constrainedAxes }
}
public class UIPointerRegion:NSObject {
    public let rect:CGRect
    public let identifier:NSCopying?
    public init(rect:CGRect,identifier:NSCopying?=nil) { self.rect=rect; self.identifier=identifier }
}
public protocol UIPointerInteractionAnimating {
    func addAnimations(_ animations:@escaping ()->Void)
    func addCompletion(_ completion:@escaping (Bool)->Void)
}
private final class PointerAnimator:UIPointerInteractionAnimating {
    var animations=[()->Void](), completions=[(Bool)->Void]()
    func addAnimations(_ body:@escaping ()->Void) { animations.append(body) }
    func addCompletion(_ body:@escaping (Bool)->Void) { completions.append(body) }
    func run() {
        UIView.animate(withDuration:0.2,animations:{ self.animations.forEach { $0() } },completion:{ flag in self.completions.forEach { $0(flag) } })
    }
}
public protocol UIPointerInteractionDelegate:AnyObject {
    func pointerInteraction(_ interaction:UIPointerInteraction,styleFor region:UIPointerRegion) -> UIPointerStyle?
    func pointerInteraction(_ interaction:UIPointerInteraction,willEnter region:UIPointerRegion,animator:UIPointerInteractionAnimating)
    func pointerInteraction(_ interaction:UIPointerInteraction,willExit region:UIPointerRegion,animator:UIPointerInteractionAnimating)
}
public extension UIPointerInteractionDelegate {
    func pointerInteraction(_ interaction:UIPointerInteraction,styleFor region:UIPointerRegion) -> UIPointerStyle? { nil }
    func pointerInteraction(_ interaction:UIPointerInteraction,willEnter region:UIPointerRegion,animator:UIPointerInteractionAnimating) {}
    func pointerInteraction(_ interaction:UIPointerInteraction,willExit region:UIPointerRegion,animator:UIPointerInteractionAnimating) {}
}
open class UIPointerInteraction:NSObject,UIInteraction {
    public private(set) weak var view:UIView?
    public weak var delegate:UIPointerInteractionDelegate?
    public var isEnabled=true
    public private(set) var style:UIPointerStyle?
    public init(delegate:UIPointerInteractionDelegate?) { self.delegate=delegate }
    open func willMove(to view:UIView?) {}
    open func didMove(to view:UIView?) { self.view=view }
    open func invalidate() {
        guard let view else { return }
        style=delegate?.pointerInteraction(self,styleFor:UIPointerRegion(rect:view.bounds))
    }
    public func stHover(_ active:Bool) {
        guard isEnabled, let view else { return }
        let region=UIPointerRegion(rect:view.bounds)
        let animator=PointerAnimator()
        if active {
            invalidate()
            delegate?.pointerInteraction(self,willEnter:region,animator:animator)
        } else {
            delegate?.pointerInteraction(self,willExit:region,animator:animator)
        }
        animator.run()
    }
}
