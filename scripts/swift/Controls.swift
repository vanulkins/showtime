@testable import UIKit

public enum ASHorizontalAlignment:UInt { case none,left,middle,right }
public enum ASVerticalAlignment:UInt { case none,top,center,bottom }
public protocol ASGestureRecognizerDelegate:UIGestureRecognizerDelegate,STAssociated {}
public protocol ASScrollViewDelegate:UIScrollViewDelegate,UIScrollViewAccessibilityDelegate,STAssociated {}
public typealias ASScrollView=UIScrollView

public struct ASControlNodeEvent:OptionSet {
    public let rawValue:UInt
    public init(rawValue:UInt) { self.rawValue=rawValue }
    public static let touchDown=Self(rawValue:1)
    public static let touchDownRepeat=Self(rawValue:2)
    public static let touchDragInside=Self(rawValue:4)
    public static let touchDragOutside=Self(rawValue:8)
    public static let touchUpInside=Self(rawValue:16)
    public static let touchUpOutside=Self(rawValue:32)
    public static let touchCancel=Self(rawValue:64)
    public static let valueChanged=Self(rawValue:4096)
    public static let primaryActionTriggered=Self(rawValue:8192)
    public static let allEvents=Self(rawValue:0xffffffff)
}
open class ASControlNode:ASDisplayNode {
    private var handlers=[(ASControlNodeEvent,STTarget)]()
    open var isEnabled=true
    open var isHighlighted=false
    open var isSelected=false
    public private(set) var isTracking=false
    public private(set) var isTouchInside=false
    public override init() { super.init() }
    public override init(viewBlock:@escaping () -> UIView) { super.init(viewBlock:viewBlock) }
    public func addTarget(_ target:Any?,action:Selector,forControlEvents events:ASControlNodeEvent) {
        removeTarget(target,action:action,forControlEvents:events)
        handlers.append((events,STTarget(target,action)))
        isUserInteractionEnabled=true
    }
    public func removeTarget(_ target:Any?,action:Selector?,forControlEvents events:ASControlNodeEvent) {
        handlers=handlers.compactMap { flags,item in
            let rest=item.matches(target,action) ? flags.subtracting(events) : flags
            return rest.isEmpty ? nil : (rest,item)
        }
    }
    public func sendActions(forControlEvents events:ASControlNodeEvent,with event:UIEvent?) {
        for (flags,item) in handlers where !flags.intersection(events).isEmpty { item.send(self,event:event) }
    }
    open func beginTracking(with touch:UITouch,with event:UIEvent?) -> Bool { true }
    open func continueTracking(with touch:UITouch,with event:UIEvent?) -> Bool { true }
    open func cancelTracking(with event:UIEvent?) {}
    open func endTracking(with touch:UITouch?,with event:UIEvent?) {}
    private func inTrackingBounds(_ touch:UITouch) -> Bool {
        let inset:CGFloat=UIScreen.main.bounds.width>=768 ? -25 : -70
        return bounds.inset(by:hitTestSlop).insetBy(dx:inset,dy:inset).contains(touch.location(in:view))
    }
    override open func touchesBegan(_ touches:Set<UITouch>,with event:UIEvent?) {
        guard isEnabled, let touch=touches.first, beginTracking(with:touch,with:event) else { return }
        isTracking=true; isTouchInside=true; isHighlighted=true
        sendActions(forControlEvents:touch.tapCount>1 ? [.touchDown,.touchDownRepeat] : .touchDown,with:event)
    }
    override open func touchesMoved(_ touches:Set<UITouch>,with event:UIEvent?) {
        guard isTracking,let touch=touches.first else { return }
        if !continueTracking(with:touch,with:event) { touchesCancelled(touches,with:event); return }
        isTouchInside=inTrackingBounds(touch); isHighlighted=isTouchInside
        let inside=point(inside:touch.location(in:view),with:event)
        sendActions(forControlEvents:inside ? .touchDragInside : .touchDragOutside,with:event)
    }
    override open func touchesEnded(_ touches:Set<UITouch>,with event:UIEvent?) {
        guard isTracking,let touch=touches.first else { return }
        isTracking=false; isTouchInside=false; isHighlighted=false
        endTracking(with:touch,with:event)
        sendActions(forControlEvents:inTrackingBounds(touch) ? .touchUpInside : .touchUpOutside,with:event)
    }
    override open func touchesCancelled(_ touches:Set<UITouch>?,with event:UIEvent?) {
        guard isTracking else { return }
        isTracking=false; isTouchInside=false; isHighlighted=false
        cancelTracking(with:event)
        sendActions(forControlEvents:.touchCancel,with:event)
    }
    open override func accessibilityActivate()->Bool {
        guard isEnabled else { return false }
        sendActions(forControlEvents:.touchUpInside,with:nil)
        return true
    }
}

#if ST_GRAPHICS
open class ASEditableTextNode:ASDisplayNode {
    public let textView=UITextView(frame:.zero)
    public override init() {
        super.init()
        let textView=self.textView
        setViewBlock { textView }
    }
    open var keyboardAppearance:UIKeyboardAppearance {
        get { textView.keyboardAppearance }
        set { textView.keyboardAppearance=newValue }
    }
    open var attributedText:NSAttributedString? {
        get { textView.attributedText }
        set { textView.attributedText=newValue }
    }
    open var selectedRange:NSRange {
        get { textView.selectedRange }
        set { textView.selectedRange=newValue }
    }
    open var typingAttributes:[NSAttributedString.Key:Any] {
        get { textView.typingAttributes }
        set { textView.typingAttributes=newValue }
    }
    open var textContainerInset:UIEdgeInsets {
        get { textView.textContainerInset }
        set { textView.textContainerInset=newValue }
    }
    open override func calculateSizeThatFits(_ size:CGSize) -> CGSize { textView.sizeThatFits(size) }
}
#endif
