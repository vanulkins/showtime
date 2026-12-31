import Foundation
import CoreGraphics

private func controlPart(_ parent:UIView,shadow:Bool=false) -> UIView {
    let v=UIView()
    v.isUserInteractionEnabled=false
    v.layer.cornerCurve = .continuous
    if shadow {
        v.layer.shadowOpacity=0.2
        v.layer.shadowRadius=2
        v.layer.shadowOffset=CGSize(width:0,height:1)
    }
    parent.addSubview(v)
    return v
}

open class UISwitch:UIControl {
    private lazy var track=controlPart(self)
    private lazy var thumb=controlPart(self,shadow:true)
    open var onTintColor:UIColor? { didSet { setNeedsLayout() } }
    open var thumbTintColor:UIColor? { didSet { setNeedsLayout() } }
    open var isOn=false { didSet { setNeedsLayout() } }
    private var initial:Bool=false
    private var start:CGPoint?
    private var dragged=false

    public override init(frame:CGRect = .zero) {
        super.init(frame:frame == .zero ? CGRect(x:0,y:0,width:51,height:31):frame)
        layoutSubviews()
    }
    public required init?(coder:NSCoder){ return nil }
    open override func sizeThatFits(_ size:CGSize) -> CGSize { bounds.size }
    open override func layoutSubviews() {
        super.layoutSubviews()
        track.frame=bounds
        track.layer.cornerRadius=bounds.height*0.5
        track.backgroundColor=isOn ? onTintColor ?? UIColor(rgb:0x34C759) : UIColor(white:0.73,alpha:0.42)
        let h=max(0,bounds.height-4)
        let w=min(max(h,bounds.width*0.52),max(0,bounds.width-4))
        thumb.frame=CGRect(x:isOn ? bounds.maxX-w-2 : bounds.minX+2,y:bounds.minY+2,width:w,height:h)
        thumb.layer.cornerRadius=h/2
        thumb.backgroundColor=thumbTintColor ?? .white
        accessibilityValue=isOn ? "1":"0"
    }
    open func setOn(_ value:Bool,animated:Bool) {
        isOn=value
        if animated { UIView.animate(withDuration:0.22,delay:0,options:[.beginFromCurrentState],animations:{ self.layoutSubviews() }) }
        else { layoutSubviews() }
    }
    open override func beginTracking(_ touch:UITouch,with event:UIEvent?) -> Bool {
        guard isEnabled else { return false }
        start=touch.location(in:self); initial=isOn; dragged=false
        return true
    }
    open override func continueTracking(_ touch:UITouch,with event:UIEvent?) -> Bool {
        let p=touch.location(in:self)
        if let start,abs(p.x-start.x)>4 { dragged=true }
        if dragged && (p.x>bounds.midX) != isOn { setOn(!isOn,animated:true) }
        return true
    }
    open override func endTracking(_ touch:UITouch?,with event:UIEvent?) {
        guard let touch,start != nil else { return }
        start=nil
        if !dragged && bounds.contains(touch.location(in:self)) { setOn(!initial,animated:true) }
        if initial != isOn { sendActions(for:.valueChanged) }
    }
    open override func cancelTracking(with event:UIEvent?) { if start != nil { setOn(initial,animated:true) }; start=nil }
}

open class UISlider:UIControl {
    private lazy var track=controlPart(self)
    private lazy var fill=controlPart(self)
    private lazy var thumb=controlPart(self,shadow:true)
    open var minimumValue:Float=0 { didSet { self.value=stored; setNeedsLayout() } }
    open var maximumValue:Float=1 { didSet { self.value=stored; setNeedsLayout() } }
    open var isContinuous=true
    open var minimumTrackTintColor:UIColor? { didSet { setNeedsLayout() } }
    open var maximumTrackTintColor:UIColor? { didSet { setNeedsLayout() } }
    open var thumbTintColor:UIColor? { didSet { setNeedsLayout() } }
    private var stored:Float=0
    open var value:Float {
        get { stored }
        set { stored=max(minimumValue,min(maximumValue,newValue)); setNeedsLayout() }
    }
    public override init(frame:CGRect = .zero) {
        super.init(frame:frame == .zero ? CGRect(x:0,y:0,width:118,height:31):frame)
        layoutSubviews()
    }
    public required init?(coder:NSCoder){ return nil }
    open func trackRect(forBounds bounds:CGRect) -> CGRect {
        CGRect(x:bounds.minX,y:bounds.midY-2,width:bounds.width,height:4)
    }
    open func thumbRect(forBounds bounds:CGRect,trackRect track:CGRect,value:Float) -> CGRect {
        let d=min(min(bounds.height,bounds.width),28)
        let fraction=maximumValue>minimumValue ? CGFloat((value-minimumValue)/(maximumValue-minimumValue)):0
        return CGRect(x:track.minX+(track.width-d)*fraction,y:track.midY-d/2,width:d,height:d)
    }
    open override func layoutSubviews() {
        super.layoutSubviews()
        track.frame=trackRect(forBounds:bounds)
        track.layer.cornerRadius=track.frame.height/2
        track.backgroundColor=maximumTrackTintColor ?? UIColor(white:0.73,alpha:0.42)
        let thumbRect=self.thumbRect(forBounds:bounds,trackRect:track.frame,value:stored)
        fill.frame=CGRect(x:track.frame.minX,y:track.frame.minY,width:max(0,thumbRect.midX-track.frame.minX),height:track.frame.height)
        fill.layer.cornerRadius=track.frame.height/2
        fill.backgroundColor=minimumTrackTintColor ?? tintColor ?? UIColor(rgb:0x007aff)
        thumb.frame=thumbRect
        thumb.layer.cornerRadius=thumbRect.height*0.5
        thumb.backgroundColor=thumbTintColor ?? .white
    }
    open func setValue(_ value:Float,animated:Bool) {
        self.value=value
        if animated { UIView.animate(withDuration:0.2,animations:{ self.layoutSubviews() }) }
        else { layoutSubviews() }
    }
    private var original:Float?
    private func adjust(_ touch:UITouch) {
        let x=touch.location(in:self).x
        let width=thumb.frame.width
        let fraction=Float((x-track.frame.minX-width/2)/max(1,track.frame.width-width))
        let old=value
        setValue(minimumValue+fraction*(maximumValue-minimumValue),animated:false)
        if isContinuous && value != old { sendActions(for:.valueChanged) }
    }
    open override func beginTracking(_ touch:UITouch,with event:UIEvent?) -> Bool {
        guard isEnabled else { return false }
        original=value
        adjust(touch)
        return true
    }
    open override func continueTracking(_ touch:UITouch,with event:UIEvent?) -> Bool { adjust(touch); return true }
    open override func endTracking(_ touch:UITouch?,with event:UIEvent?) {
        if let touch { adjust(touch) }
        if !isContinuous && value != original { sendActions(for:.valueChanged) }
        original=nil
    }
    open override func cancelTracking(with event:UIEvent?) {
        if let original { setValue(original,animated:true) }
        original=nil
    }
}

open class CAEmitterCell:NSObject {
    public var name:String?
    public var isEnabled=true
    public var contents:Any?
    public var contentsScale:CGFloat=1
    public var birthRate:Float=0,lifetime:Float=0,lifetimeRange:Float=0
    public var velocity:CGFloat=0,velocityRange:CGFloat=0
    public var emissionLatitude:CGFloat=0,emissionLongitude:CGFloat=0,emissionRange:CGFloat=0
    public var xAcceleration:CGFloat=0,yAcceleration:CGFloat=0,zAcceleration:CGFloat=0
    public var scale:CGFloat=1,scaleRange:CGFloat=0,scaleSpeed:CGFloat=0
    public var spin:CGFloat=0,spinRange:CGFloat=0
    public var color:CGColor?
    public var redRange:Float=0,greenRange:Float=0,blueRange:Float=0,alphaRange:Float=0
    public var redSpeed:Float=0,greenSpeed:Float=0,blueSpeed:Float=0,alphaSpeed:Float=0
    public var emitterCells:[CAEmitterCell]?
}
