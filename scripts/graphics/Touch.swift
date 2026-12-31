import Foundation

public protocol UIGestureRecognizerDelegate:AnyObject {
    func gestureRecognizerShouldBegin(_ gestureRecognizer:UIGestureRecognizer) -> Bool
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldReceive touch:UITouch) -> Bool
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldReceive press:UIPress) -> Bool
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldReceive event:UIEvent) -> Bool
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldRecognizeSimultaneouslyWith other:UIGestureRecognizer) -> Bool
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldRequireFailureOf other:UIGestureRecognizer) -> Bool
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldBeRequiredToFailBy other:UIGestureRecognizer) -> Bool
}
public extension UIGestureRecognizerDelegate {
    func gestureRecognizerShouldBegin(_ gestureRecognizer:UIGestureRecognizer) -> Bool { true }
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldReceive touch:UITouch) -> Bool { true }
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldReceive press:UIPress) -> Bool { true }
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldReceive event:UIEvent) -> Bool { true }
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldRecognizeSimultaneouslyWith other:UIGestureRecognizer) -> Bool { false }
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldRequireFailureOf other:UIGestureRecognizer) -> Bool { false }
    func gestureRecognizer(_ gestureRecognizer:UIGestureRecognizer,shouldBeRequiredToFailBy other:UIGestureRecognizer) -> Bool { false }
}

open class UIPanGestureRecognizer:UIGestureRecognizer {
    public var allowedScrollTypesMask:UIScrollTypeMask=[]
    public var maximumNumberOfTouches=Int.max
    public var minimumNumberOfTouches=1
    private var start=CGPoint.zero
    private var rate=CGPoint.zero
    private var lastTime:Double=0
    open override func reset() { super.reset(); rate = .zero }
    public func translation(in view:UIView?)->CGPoint {
        let p=location(in:view), o=view?.convert(start,from:nil) ?? start
        return CGPoint(x:p.x-o.x,y:p.y-o.y)
    }
    public func setTranslation(_ t:CGPoint,in view:UIView?) {
        let p=location(in:view)
        let o=CGPoint(x:p.x-t.x,y:p.y-t.y)
        start=view?.convert(o,to:nil) ?? o
    }
    public func velocity(in view:UIView?)->CGPoint {
        guard let view else { return rate }
        let a=view.convert(CGPoint.zero,from:nil), b=view.convert(rate,from:nil)
        return CGPoint(x:b.x-a.x,y:b.y-a.y)
    }
    open override func touchesBegan(_ touches:Set<UITouch>,with event:UIEvent) {
        start=stLocation
        lastTime=event.timestamp
        if touches.count<minimumNumberOfTouches || touches.count>maximumNumberOfTouches { state = .failed }
    }
    open override func touchesMoved(_ touches:Set<UITouch>,with event:UIEvent) {
        guard let touch=touches.first else { return }
        let d=max(1.0/60,event.timestamp-lastTime)
        rate=CGPoint(x:(stLocation.x-touch.previousPoint.x)/d,y:(stLocation.y-touch.previousPoint.y)/d)
        lastTime=event.timestamp
        if state == .possible {
            let t=translation(in:view)
            if hypot(t.x,t.y)<4 { return }
            if delegate?.gestureRecognizerShouldBegin(self)==false || view?.gestureRecognizerShouldBegin(self)==false { state = .failed; return }
            state = .began
        } else { state = .changed }
    }
    open override func touchesEnded(_ touches:Set<UITouch>,with event:UIEvent) {
        if event.timestamp-lastTime>0.15 { rate = .zero }
        state = (state == .began || state == .changed) ? .ended : .failed
    }
}

final class STTouchSequence {
    weak var root:UIView?
    let hit:UIView
    let touch=UITouch()
    let event=UIEvent()
    var active=[UIGestureRecognizer]()
    var tracking=false
    var cancelled=false
    var control:UIControl? { hit as? UIControl }
    init?(root:UIView,point:CGPoint) {
        guard let hit=root.hitTest(point,with:event) else { return nil }
        self.root=root; self.hit=hit
        touch.view=hit; touch.windowPoint=root.toWindow(point); touch.previousPoint=touch.windowPoint
        event.allTouches=[touch]
        var ancestor:UIView?=hit
        while let current=ancestor {
            active+=current.gestures.filter { g in
                g.isEnabled && (g.allowedTouchTypes.isEmpty || g.allowedTouchTypes.contains(NSNumber(value:touch.type.rawValue))) && (g.delegate?.gestureRecognizer(g,shouldReceive:touch) ?? true)
            }
            ancestor=current.superview
        }
        for g in active {
            g.reset()
            g.stLocation=touch.windowPoint; g.stCount=1
            g.touchesBegan([touch],with:event)
        }
        hit.stOwner?.touchesBegan([touch],with:event)
        hit.touchesBegan([touch],with:event)
        if let c=control,c.isEnabled,c.beginTracking(touch,with:event) {
            tracking=true; c.isTracking=true; c.isHighlighted=true; c.sendActions(for:.touchDown)
        }
        resolve()
    }
    private func resolve() {
        let recognized=active.filter { $0.state == .ended || $0.state == .began || $0.state == .changed }
        for winner in recognized {
            for other in active where other !== winner && other.state == .possible {
                if winner.canPrevent(other) && other.canBePrevented(by:winner)
                    && winner.delegate?.gestureRecognizer(winner,shouldRecognizeSimultaneouslyWith:other) != true
                    && other.delegate?.gestureRecognizer(other,shouldRecognizeSimultaneouslyWith:winner) != true {
                    other.state = .failed
                }
            }
        }
        if recognized.contains(where:{ $0.cancelsTouchesInView }) { cancelReceiver() }
    }
    func move(to point:CGPoint) {
        guard let root else { return }
        touch.previousPoint=touch.windowPoint
        touch.windowPoint=root.toWindow(point)
        touch.timestamp=event.timestamp
        touch.phase = .moved
        for g in active where g.state == .possible || g.state == .began || g.state == .changed {
            g.stLocation=touch.windowPoint
            g.touchesMoved([touch],with:event)
        }
        resolve()
        if cancelled { return }
        hit.stOwner?.touchesMoved([touch],with:event)
        hit.touchesMoved([touch],with:event)
        if let c=control, tracking {
            if !c.continueTracking(touch,with:event) { cancelReceiver(); return }
            let inside=c.point(inside:touch.location(in:c),with:event)
            if c.isHighlighted != inside { c.sendActions(for:inside ? .touchDragEnter : .touchDragExit) }
            c.isHighlighted=inside
            c.sendActions(for:inside ? .touchDragInside : .touchDragOutside)
        }
    }
    private func cancelReceiver() {
        if cancelled { return }
        cancelled=true
        hit.stOwner?.touchesCancelled([touch],with:event)
        hit.touchesCancelled([touch],with:event)
        if tracking { control?.isTracking=false; control?.isHighlighted=false; control?.sendActions(for:.touchCancel); tracking=false }
    }
    func finish(cancelled requested:Bool) -> Bool {
        touch.phase=requested ? .cancelled : .ended
        touch.timestamp=event.timestamp
        for g in active where g.state == .possible || g.state == .began || g.state == .changed {
            g.stCount=0
            if requested { g.touchesCancelled([touch],with:event) }
            else { g.touchesEnded([touch],with:event) }
            resolve()
        }
        if requested { cancelReceiver(); return false }
        let recognized=active.contains { $0.state == .ended }
        if cancelled { return recognized }
        hit.stOwner?.touchesEnded([touch],with:event)
        hit.touchesEnded([touch],with:event)
        if let c=control, tracking {
            let inside=c.point(inside:touch.location(in:c),with:event)
            c.endTracking(touch,with:event)
            c.isTracking=false
            c.isHighlighted=false
            c.sendActions(for:inside ? [.touchUpInside,.primaryActionTriggered] : .touchUpOutside)
            return true
        }
        return recognized || hit.stOwner != nil
    }
}

open class UILongPressGestureRecognizer:UIGestureRecognizer {
    public var minimumPressDuration:TimeInterval=0.5
    public var allowableMovement:CGFloat=10
    public var numberOfTouchesRequired=1
    public var numberOfTapsRequired=0
    private var start=CGPoint.zero
    private var timer:Timer?
    private func fire() {
        guard state == .possible,isEnabled else { return }
        if delegate?.gestureRecognizerShouldBegin(self)==false || view?.gestureRecognizerShouldBegin(self)==false {
            state = .failed
        } else { state = .began }
    }
    open override func reset() { timer?.invalidate();timer=nil; super.reset() }
    open override func touchesBegan(_ touches:Set<UITouch>,with event:UIEvent) {
        guard touches.count==numberOfTouchesRequired else { state = .failed;return }
        start=stLocation
        if minimumPressDuration<=0 { fire();return }
        timer=Timer(timeInterval:minimumPressDuration,target:self,selector:Selector("fire",UILongPressGestureRecognizer.fire),userInfo:nil,repeats:false)
        RunLoop.current.add(timer!,forMode:.common)
    }
    open override func touchesMoved(_ touches:Set<UITouch>,with event:UIEvent) {
        if state == .possible && hypot(stLocation.x-start.x,stLocation.y-start.y)>allowableMovement {
            timer?.invalidate()
            state = .failed
        } else if state == .began || state == .changed { state = .changed }
    }
    open override func touchesEnded(_ touches:Set<UITouch>,with event:UIEvent) {
        timer?.invalidate()
        state = state == .possible ? .failed:.ended
    }
    open override func touchesCancelled(_ touches:Set<UITouch>,with event:UIEvent) {
        timer?.invalidate()
        state = .cancelled
    }
}
