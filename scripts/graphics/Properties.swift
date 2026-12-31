import Foundation
import CoreGraphics

func stValues(_ object:Any?) -> [CGFloat]? {
    if let n=object as? NSNumber { return [CGFloat(n.doubleValue)] }
    if let n=object as? CGFloat { return [n] }
    if let p=object as? CGPoint { return [p.x,p.y] }
    if let s=object as? CGSize { return [s.width,s.height] }
    if let r=object as? CGRect { return [r.origin.x,r.origin.y,r.width,r.height] }
    if let t=object as? CATransform3D { return t.entries }
    if let c=object as? CGColor { return c.rgba }
    if let c=object as? UIColor { return c.rgba }
    if let v=object as? NSValue {
        let type=String(cString:v.objCType)
        if type.hasPrefix("{CGPoint=") || type.hasPrefix("{_NSPoint=") { return stValues(v.cgPointValue) }
        if type.hasPrefix("{CGSize=") || type.hasPrefix("{_NSSize=") { return stValues(v.cgSizeValue) }
        if type.hasPrefix("{CGRect=") || type.hasPrefix("{_NSRect=") { return stValues(v.cgRectValue) }
        if type == "[16d]" { return v.caTransform3DValue.entries }
    }
    if let values=object as? [NSNumber] { return values.map { CGFloat($0.doubleValue) } }
    if let colors=object as? [CGColor] { return colors.flatMap { $0.rgba } }
    return nil
}

private func stSum(_ a:[CGFloat], _ b:[CGFloat], _ sign:CGFloat=1) -> [CGFloat] {
    zip(a,b).map { $0.0 + sign*$0.1 }
}

extension CALayer {
    private func read(_ key:String)->Any? {
        switch key {
        case "opacity": return opacity
        case "hidden": return isHidden
        case "position": return position
        case "position.x": return position.x
        case "position.y": return position.y
        case "zPosition": return zPosition
        case "anchorPoint": return anchorPoint
        case "bounds": return bounds
        case "bounds.origin": return bounds.origin
        case "bounds.origin.x": return bounds.origin.x
        case "bounds.origin.y": return bounds.origin.y
        case "bounds.size": return bounds.size
        case "bounds.size.width": return bounds.width
        case "bounds.size.height": return bounds.height
        case "backgroundColor": return backgroundColor
        case "borderColor": return borderColor
        case "borderWidth": return borderWidth
        case "cornerRadius": return cornerRadius
        case "shadowColor": return shadowColor
        case "shadowOffset": return shadowOffset
        case "shadowOpacity": return shadowOpacity
        case "shadowRadius": return shadowRadius
        case "contents": return contents
        case "contentsMultiplyColor":return stLayerTintColor
        case "contentsRect": return contentsRect
        case "contentsCenter": return contentsCenter
        case "fillColor": return (self as? CAShapeLayer)?.fillColor
        case "strokeColor": return (self as? CAShapeLayer)?.strokeColor
        case "lineWidth": return (self as? CAShapeLayer)?.lineWidth
        case "lineDashPhase": return (self as? CAShapeLayer)?.lineDashPhase
        case "strokeStart": return (self as? CAShapeLayer)?.strokeStart
        case "strokeEnd": return (self as? CAShapeLayer)?.strokeEnd
        case "startPoint": return (self as? CAGradientLayer)?.startPoint
        case "endPoint": return (self as? CAGradientLayer)?.endPoint
        case "locations": return (self as? CAGradientLayer)?.locations
        case "colors": return (self as? CAGradientLayer)?.colors
        default: break
        }
        let parts=key.split(separator:".",maxSplits:1)
        if parts.first=="transform" || parts.first=="sublayerTransform" {
            let t=parts.first=="transform" ? transform : sublayerTransform
            if parts.count==1 { return t }
            switch parts[1] {
            case "scale","scale.x": return hypot(t.m11,t.m12)
            case "scale.y": return hypot(t.m21,t.m22)
            case "scale.z": return t.m33
            case "translation": return CGPoint(x:t.m41,y:t.m42)
            case "translation.x": return t.m41
            case "translation.y": return t.m42
            case "translation.z": return t.m43
            case "rotation","rotation.z": return atan2(t.m12,t.m11)
            case "rotation.y": return atan2(-t.m13,t.m11)
            case "rotation.x": return atan2(t.m23,t.m22)
            default: break
            }
        }
        return customValues[key]
    }
    private func write(_ key:String,_ v:[CGFloat]) {
        guard let x=v.first else { return }
        let y=v.count>=2 ? v[1] : x
        let p=CGPoint(x:x,y:y), s=CGSize(width:x,height:y)
        var r:CGRect { v.count>=4 ? CGRect(x:x,y:y,width:v[2],height:v[3]) : .zero }
        var c:CGColor? { v.count>=4 ? CGColor(red:x,green:y,blue:v[2],alpha:v[3]) : nil }
        switch key {
        case "opacity": opacity=Float(x)
        case "hidden": isHidden=x>=0.5
        case "position": position=p
        case "position.x": position.x=x
        case "position.y": position.y=x
        case "zPosition": zPosition=x
        case "anchorPoint": anchorPoint=p
        case "bounds": bounds=r
        case "bounds.origin": bounds.origin=p
        case "bounds.origin.x": bounds.origin.x=x
        case "bounds.origin.y": bounds.origin.y=x
        case "bounds.size": bounds.size=s
        case "bounds.size.width": bounds.size.width=x
        case "bounds.size.height": bounds.size.height=x
        case "backgroundColor": backgroundColor=c
        case "borderColor": borderColor=c
        case "borderWidth": borderWidth=x
        case "cornerRadius": cornerRadius=x
        case "shadowColor": shadowColor=c
        case "shadowOffset": shadowOffset=s
        case "shadowOpacity": shadowOpacity=Float(x)
        case "shadowRadius": shadowRadius=x
        case "contentsRect": contentsRect=r
        case "contentsCenter": contentsCenter=r
        case "lineWidth": (self as? CAShapeLayer)?.lineWidth=x
        case "lineDashPhase": (self as? CAShapeLayer)?.lineDashPhase=x
        case "strokeStart": (self as? CAShapeLayer)?.strokeStart=x
        case "strokeEnd": (self as? CAShapeLayer)?.strokeEnd=x
        case "fillColor": (self as? CAShapeLayer)?.fillColor=c
        case "strokeColor": (self as? CAShapeLayer)?.strokeColor=c
        case "startPoint": (self as? CAGradientLayer)?.startPoint=p
        case "endPoint": (self as? CAGradientLayer)?.endPoint=p
        case "locations": (self as? CAGradientLayer)?.locations=v.map { NSNumber(value:Double($0)) }
        case "colors":
            if v.count%4 == 0 {
                (self as? CAGradientLayer)?.colors=stride(from:0,to:v.count,by:4).map {
                    CGColor(red:v[$0],green:v[$0+1],blue:v[$0+2],alpha:v[$0+3])
                }
            }
        default:
            let parts=key.split(separator:".",maxSplits:1)
            if parts.first != "transform" && parts.first != "sublayerTransform" {
                customValues[key] = v.count==1 ? x as Any : v as Any
                return
            }
            var t=parts.first=="transform" ? transform : sublayerTransform
            let prop=parts.count>1 ? parts[1] : ""
            switch prop {
            case "": if v.count==16 { t=CATransform3D(v) }
            case "translation": t.m41=x; t.m42=y
            case "translation.x": t.m41=x
            case "translation.y": t.m42=x
            case "translation.z": t.m43=x
            case "scale","scale.x","scale.y","scale.z":
                if prop=="scale" || prop=="scale.x" {
                    let r=hypot(t.m11,t.m12)
                    if r==0 { t.m11=x } else { t.m11 *= x/r; t.m12 *= x/r }
                }
                if prop=="scale" || prop=="scale.y" {
                    let r=hypot(t.m21,t.m22)
                    if r==0 { t.m22=x } else { t.m21 *= x/r; t.m22 *= x/r }
                }
                if prop=="scale" || prop=="scale.z" { t.m33=x }
            case "rotation","rotation.x","rotation.y","rotation.z":
                let angle=x-((read(key) as? CGFloat) ?? 0)
                t=CATransform3DRotate(t,angle,prop=="rotation.x" ? 1:0,prop=="rotation.y" ? 1:0,
                                      (prop=="rotation" || prop=="rotation.z") ? 1:0)
            default: return
            }
            if parts.first=="transform" { transform=t } else { sublayerTransform=t }
        }
    }
    public func value(forKey key:String) -> Any? { read(key) }
    public func value(forKeyPath key:String) -> Any? { read(key) }
    public func setValue(_ value:Any?,forKey key:String) {
        if key=="contentsMultiplyColor" { stLayerTintColor=value as? CGColor }
        else if let values=stValues(value) { write(key,values) }
        else if key=="contents" { contents=value }
        else { customValues[key]=value }
    }
    public func setValue(_ value:Any?,forKeyPath key:String) { setValue(value,forKey:key) }

    func apply(_ animation:CAAnimation,time:Double) {
        guard var progress=animation.sample(time:time) else { return }
        if let group=animation as? CAAnimationGroup {
            for part in group.animations ?? [] { apply(part,time:progress*group.duration-part.beginTime) }
            return
        }
        guard let a=animation as? CAPropertyAnimation, var key=a.keyPath else { return }
        if key=="transform",let fn=a.valueFunction { key=fn.name.keyPath }
        let model=stValues(read(key))
        let p:[CGFloat]?, q:[CGFloat]?
        if let k=a as? CAKeyframeAnimation {
            var values=k.values ?? []
            var times=k.keyTimes?.map { $0.doubleValue } ?? []
            if let path=k.path, let context=CGContext(stWidth:1,height:1) {
                context.addPath(path)
                let segments=context.stSegments()
                guard let first=segments.first else { return }
                let length=segments.reduce(CGFloat.zero) { $0+$1.2 }
                var d:CGFloat=0
                values=[first.0]; times=[0]
                for (_,end,delta) in segments {
                    d+=delta; values.append(end); times.append(Double(d/length))
                }
            }
            guard !values.isEmpty else { return }
            if values.count==1 { setValue(values[0],forKey:key); return }
            if times.count != values.count { times=values.indices.map { Double($0)/Double(values.count-1) } }
            let i=min(max(0,(times.lastIndex { $0<=progress } ?? 0)),values.count-2)
            let span=times[i+1]-times[i]
            progress=span<=0 ? 1 : (progress-times[i])/span
            if k.calculationMode == .discrete { progress=progress>=1 ? 1:0 }
            else if let f=k.timingFunctions, i<f.count { progress=f[i].solve(progress) }
            if key=="contents" { contents=values[progress>=1 ? i+1 : i]; return }
            p=stValues(values[i]); q=stValues(values[i+1])
        } else if let b=a as? CABasicAnimation {
            if let s=b as? CASpringAnimation { progress=s.displacement(progress) }
            let start=stValues(b.fromValue), end=stValues(b.toValue), delta=stValues(b.byValue)
            if let delta {
                if let end { p=stSum(end,delta,-1); q=end }
                else { let initial=start ?? model ?? delta.map { _ in 0 }; p=initial; q=stSum(initial,delta) }
            } else {
                p=start ?? (b.isAdditive ? end?.map { _ in 0 } : model)
                q=end ?? (b.isAdditive ? start?.map { _ in 0 } : model)
            }
        } else { return }
        guard let p, let q, p.count==q.count else { return }
        var next=zip(p,q).map { $0.0+($0.1-$0.0)*CGFloat(progress) }
        if a.isAdditive, let model, model.count==next.count { next=stSum(model,next) }
        write(key,next)
    }
}
