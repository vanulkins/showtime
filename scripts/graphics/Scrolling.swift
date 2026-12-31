import Foundation

public protocol UIScrollViewDelegate:AnyObject {
    func scrollViewDidScroll(_ scrollView:UIScrollView)
    func scrollViewDidZoom(_ scrollView:UIScrollView)
    func scrollViewWillBeginDragging(_ scrollView:UIScrollView)
    func scrollViewWillEndDragging(_ scrollView:UIScrollView,withVelocity velocity:CGPoint,targetContentOffset:UnsafeMutablePointer<CGPoint>)
    func scrollViewDidEndDragging(_ scrollView:UIScrollView,willDecelerate decelerate:Bool)
    func scrollViewWillBeginDecelerating(_ scrollView:UIScrollView)
    func scrollViewDidEndDecelerating(_ scrollView:UIScrollView)
    func scrollViewDidEndScrollingAnimation(_ scrollView:UIScrollView)
    func viewForZooming(in scrollView:UIScrollView) -> UIView?
    func scrollViewWillBeginZooming(_ scrollView:UIScrollView,with view:UIView?)
    func scrollViewDidEndZooming(_ scrollView:UIScrollView,with view:UIView?,atScale scale:CGFloat)
    func scrollViewShouldScrollToTop(_ scrollView:UIScrollView) -> Bool
    func scrollViewDidScrollToTop(_ scrollView:UIScrollView)
    func scrollViewDidChangeAdjustedContentInset(_ scrollView:UIScrollView)
}
public extension UIScrollViewDelegate {
    func scrollViewDidScroll(_ scrollView:UIScrollView) {}
    func scrollViewDidZoom(_ scrollView:UIScrollView) {}
    func scrollViewWillBeginDragging(_ scrollView:UIScrollView) {}
    func scrollViewWillEndDragging(_ scrollView:UIScrollView,withVelocity velocity:CGPoint,targetContentOffset:UnsafeMutablePointer<CGPoint>) {}
    func scrollViewDidEndDragging(_ scrollView:UIScrollView,willDecelerate decelerate:Bool) {}
    func scrollViewWillBeginDecelerating(_ scrollView:UIScrollView) {}
    func scrollViewDidEndDecelerating(_ scrollView:UIScrollView) {}
    func scrollViewDidEndScrollingAnimation(_ scrollView:UIScrollView) {}
    func viewForZooming(in scrollView:UIScrollView) -> UIView? { nil }
    func scrollViewWillBeginZooming(_ scrollView:UIScrollView,with view:UIView?) {}
    func scrollViewDidEndZooming(_ scrollView:UIScrollView,with view:UIView?,atScale scale:CGFloat) {}
    func scrollViewShouldScrollToTop(_ scrollView:UIScrollView) -> Bool { true }
    func scrollViewDidScrollToTop(_ scrollView:UIScrollView) {}
    func scrollViewDidChangeAdjustedContentInset(_ scrollView:UIScrollView) {}
}
public protocol UIScrollViewAccessibilityDelegate:AnyObject {
    func accessibilityScrollStatus(for scrollView:UIScrollView)->String?
    func accessibilityAttributedScrollStatus(for scrollView:UIScrollView)->NSAttributedString?
}
public extension UIScrollViewAccessibilityDelegate {
    func accessibilityScrollStatus(for scrollView:UIScrollView)->String? { nil }
    func accessibilityAttributedScrollStatus(for scrollView:UIScrollView)->NSAttributedString? { nil }
}

open class UIScrollView:UIView {
    public enum IndicatorStyle:Int { case `default`,black,white }
    public enum ContentInsetAdjustmentBehavior:Int { case automatic,scrollableAxes,never,always }
    public enum KeyboardDismissMode:Int { case none,onDrag,interactive }
    public struct DecelerationRate:RawRepresentable,Equatable {
        public let rawValue:CGFloat
        public init(rawValue:CGFloat) { self.rawValue=rawValue }
        public static let normal=Self(rawValue:0.998)
        public static let fast=Self(rawValue:0.99)
    }
    open weak var delegate:UIScrollViewDelegate?
    open var contentSize:CGSize = .zero
    open var contentOffset:CGPoint {
        get { bounds.origin }
        set {
            if bounds.origin != newValue {
                bounds.origin=newValue
                delegate?.scrollViewDidScroll(self)
            }
        }
    }
    public var contentInset:UIEdgeInsets = .zero {
        didSet { if contentInset != oldValue { delegate?.scrollViewDidChangeAdjustedContentInset(self) } }
    }
    public var contentInsetAdjustmentBehavior:ContentInsetAdjustmentBehavior = .automatic
    public var adjustedContentInset:UIEdgeInsets {
        if contentInsetAdjustmentBehavior == .never { return contentInset }
        let v=safeAreaInsets, i=contentInset
        return UIEdgeInsets(top:i.top+v.top,left:i.left+v.left,bottom:i.bottom+v.bottom,right:i.right+v.right)
    }
    public var scrollIndicatorInsets:UIEdgeInsets = .zero
    public var verticalScrollIndicatorInsets:UIEdgeInsets = .zero
    public var horizontalScrollIndicatorInsets:UIEdgeInsets = .zero
    public var automaticallyAdjustsScrollIndicatorInsets=true
    public var keyboardDismissMode:KeyboardDismissMode = .none
    public var indicatorStyle:IndicatorStyle = .default
    public var decelerationRate:DecelerationRate = .normal
    public var showsVerticalScrollIndicator=true
    public var showsHorizontalScrollIndicator=true
    public var isScrollEnabled=true { didSet { panGestureRecognizer.isEnabled=isScrollEnabled } }
    public let topEdgeEffect=UIScrollEdgeEffect(),bottomEdgeEffect=UIScrollEdgeEffect()
    public let leftEdgeEffect=UIScrollEdgeEffect(),rightEdgeEffect=UIScrollEdgeEffect()
    public var scrollsToTop=true
    public var allowsKeyboardScrolling=true
    public var bounces=true
    public var alwaysBounceVertical=false
    public var alwaysBounceHorizontal=false
    public var isDirectionalLockEnabled=false
    public var isPagingEnabled=false
    public var delaysContentTouches=true
    public var canCancelContentTouches=true
    public var minimumZoomScale:CGFloat=1
    public var maximumZoomScale:CGFloat=1
    public var zoomScale:CGFloat=1 {
        didSet {
            if let target=delegate?.viewForZooming(in:self) {
                target.transform=CGAffineTransform(scaleX:zoomScale,y:zoomScale)
            }
            delegate?.scrollViewDidZoom(self)
        }
    }
    public var bouncesZoom=true
    public var isZooming=false
    public private(set) var isDragging=false
    open var isTracking:Bool { panGestureRecognizer.numberOfTouches>0 }
    open var isDecelerating:Bool { decelerating }
    private var decelerating=false
    public let panGestureRecognizer=UIPanGestureRecognizer()
    private var dragStart=CGPoint.zero
    private var link:CADisplayLink?
    public override init(frame:CGRect = .zero) {
        super.init(frame:frame); clipsToBounds=true
        panGestureRecognizer.stHandler={ [weak self] _ in self?.drag() }
        addGestureRecognizer(panGestureRecognizer)
    }
    public required init?(coder:NSCoder){ return nil }
    deinit { link?.invalidate() }
    open func touchesShouldCancel(in view:UIView)->Bool { !(view is UIControl) }
    open func touchesShouldBegin(_ touches:Set<UITouch>,with event:UIEvent?,in view:UIView)->Bool { true }
    open override func gestureRecognizerShouldBegin(_ gestureRecognizer:UIGestureRecognizer)->Bool {
        if gestureRecognizer !== panGestureRecognizer { return super.gestureRecognizerShouldBegin(gestureRecognizer) }
        guard isScrollEnabled else { return false }
        let t=panGestureRecognizer.translation(in:superview)
        let i=adjustedContentInset
        let horizontal=alwaysBounceHorizontal || contentSize.width+i.left+i.right>bounds.width
        let vertical=alwaysBounceVertical || contentSize.height+i.top+i.bottom>bounds.height
        if abs(t.x)>abs(t.y) { return horizontal }
        return vertical
    }
    private func constrained(_ p:CGPoint,rubberBand:Bool=false)->CGPoint {
        let i=adjustedContentInset
        func clamp(_ value:CGFloat,_ start:CGFloat,_ span:CGFloat,_ content:CGFloat,_ end:CGFloat,_ bounce:Bool)->CGFloat {
            let lo = -start, hi=max(lo,content+end-span)
            let limit=min(max(value,lo),hi)
            guard value != limit, rubberBand && bounces, bounce || hi>lo else { return limit }
            let delta=value-limit
            return limit + (delta<0 ? -1:1)*span*(1-1/(1+0.55*abs(delta)/max(span,1)))
        }
        return CGPoint(x:clamp(p.x,i.left,bounds.width,contentSize.width,i.right,alwaysBounceHorizontal),
                       y:clamp(p.y,i.top,bounds.height,contentSize.height,i.bottom,alwaysBounceVertical))
    }
    private func cancelScroll() {
        link?.invalidate(); link=nil
        if decelerating { decelerating=false; delegate?.scrollViewDidEndDecelerating(self) }
    }
    private func drag() {
        let g=panGestureRecognizer
        switch g.state {
        case .began:
            cancelScroll()
            isDragging=true; dragStart=contentOffset
            delegate?.scrollViewWillBeginDragging(self)
            fallthrough
        case .changed:
            let delta=g.translation(in:superview)
            contentOffset=constrained(CGPoint(x:dragStart.x-delta.x,y:dragStart.y-delta.y),rubberBand:true)
        case .cancelled,.ended:
            isDragging=false
            let rate=min(0.99999,max(0,decelerationRate.rawValue))
            let travel=rate/(1-rate)
            let raw=g.velocity(in:superview)
            let v=g.state == .ended ? CGPoint(x:-raw.x/1000,y:-raw.y/1000) : .zero
            var proposed=CGPoint(x:contentOffset.x+travel*v.x,y:contentOffset.y+travel*v.y)
            if isPagingEnabled {
                if bounds.width>0 { proposed.x=(proposed.x/bounds.width).rounded()*bounds.width }
                if bounds.height>0 { proposed.y=(proposed.y/bounds.height).rounded()*bounds.height }
            }
            var target=constrained(proposed)
            delegate?.scrollViewWillEndDragging(self,withVelocity:v,targetContentOffset:&target)
            target=constrained(target)
            let distance=hypot(contentOffset.x-target.x,contentOffset.y-target.y)
            delegate?.scrollViewDidEndDragging(self,willDecelerate:distance>0)
            if distance>0 {
                decelerating=true
                delegate?.scrollViewWillBeginDecelerating(self)
                animate(to:target,duration:min(1.5,max(0.22,Double(distance)/max(1,hypot(v.x,v.y)*350))),decay:true)
            }
        default: break
        }
    }
    private func animate(to target:CGPoint,duration:Double,decay:Bool) {
        let start=contentOffset, begin=CACurrentMediaTime()
        let k=Double(decelerationRate.rawValue)
        let driver=CADisplayLink { [weak self] link in
            guard let self else { link.invalidate(); return }
            let u=min(1,(CACurrentMediaTime()-begin)/duration)
            let normalized=decay && k>0 && k<1 ? (1-pow(k,1000*u*duration))/(1-pow(k,1000*duration)) : u*u*(3-2*u)
            let t=CGFloat(normalized)
            self.contentOffset=CGPoint(x:start.x+(target.x-start.x)*t,y:start.y+(target.y-start.y)*t)
            if u>=1-1e-10 {
                self.cancelScroll()
                if !decay { self.delegate?.scrollViewDidEndScrollingAnimation(self) }
            }
        }
        link=driver; driver.add(to:.main,forMode:.common)
    }
    public func setContentOffset(_ p:CGPoint,animated:Bool) {
        cancelScroll()
        if animated && p != contentOffset { animate(to:p,duration:0.25,decay:false) }
        else { contentOffset=p }
    }
    public func scrollRectToVisible(_ rect:CGRect,animated:Bool) {
        var p=contentOffset
        if rect.minX<bounds.minX { p.x=rect.minX }
        else if rect.maxX>bounds.maxX { p.x=rect.maxX-bounds.width }
        if rect.minY<bounds.minY { p.y=rect.minY }
        else if rect.maxY>bounds.maxY { p.y=rect.maxY-bounds.height }
        setContentOffset(constrained(p),animated:animated)
    }
    public func setZoomScale(_ scale:CGFloat,animated:Bool) {
        zoomScale=min(max(scale,minimumZoomScale),maximumZoomScale)
    }
    public func flashScrollIndicators() { setNeedsDisplay() }
}

public final class UIScrollEdgeEffect {
    public enum Style { case automatic,hard,soft }
    public var style:Style = .automatic
    public var isHidden=false
}
public struct UIScrollTypeMask:OptionSet {
    public let rawValue:UInt
    public init(rawValue:UInt) { self.rawValue=rawValue }
    public static let discrete=Self(rawValue:1)
    public static let continuous=Self(rawValue:2)
    public static let all:Self=[.discrete,.continuous]
}
public extension UIScrollViewDelegate {
    func scrollViewShouldScroll(toTop scrollView:UIScrollView)->Bool { scrollViewShouldScrollToTop(scrollView) }
    func scrollViewDidScroll(toTop scrollView:UIScrollView) { scrollViewDidScrollToTop(scrollView) }
}

extension UIGestureRecognizer:Equatable {
    public static func ==(a:UIGestureRecognizer,b:UIGestureRecognizer)->Bool { a === b }
}
public protocol UIKeyInput:AnyObject {
    var hasText:Bool { get }
    func insertText(_ value:String)
    func deleteBackward()
}
extension UITextView:UIKeyInput { public var hasText:Bool { !(text ?? "").isEmpty } }
extension UITextField:UIKeyInput { public var hasText:Bool { !(text ?? "").isEmpty } }

extension UIView {
    private func stRect(_ r:CGRect,convert:(CGPoint)->CGPoint) -> CGRect {
        if r.isNull || r.isInfinite { return r }
        let points=[CGPoint(x:r.minX,y:r.minY),CGPoint(x:r.maxX,y:r.minY),
                    CGPoint(x:r.minX,y:r.maxY),CGPoint(x:r.maxX,y:r.maxY)]
        return points.map(convert).reduce(CGRect.null) { $0.union(CGRect(origin:$1,size:.zero)) }
    }
    public func convert(_ rect:CGRect,to other:UIView?) -> CGRect { stRect(rect) { self.convert($0,to:other) } }
    public func convert(_ rect:CGRect,from other:UIView?) -> CGRect { stRect(rect) { self.convert($0,from:other) } }
}
