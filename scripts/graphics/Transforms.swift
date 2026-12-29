import Foundation
import CoreGraphics

// Row-vector matrices, with translation in m41...m43.
public struct CATransform3D: Equatable {
    public var m11,m12,m13,m14,m21,m22,m23,m24,m31,m32,m33,m34,m41,m42,m43,m44: CGFloat
    public init(m11:CGFloat = 0,m12:CGFloat = 0,m13:CGFloat = 0,m14:CGFloat = 0,
                m21:CGFloat = 0,m22:CGFloat = 0,m23:CGFloat = 0,m24:CGFloat = 0,
                m31:CGFloat = 0,m32:CGFloat = 0,m33:CGFloat = 0,m34:CGFloat = 0,
                m41:CGFloat = 0,m42:CGFloat = 0,m43:CGFloat = 0,m44:CGFloat = 0) {
        self.m11=m11; self.m12=m12; self.m13=m13; self.m14=m14
        self.m21=m21; self.m22=m22; self.m23=m23; self.m24=m24
        self.m31=m31; self.m32=m32; self.m33=m33; self.m34=m34
        self.m41=m41; self.m42=m42; self.m43=m43; self.m44=m44
    }
    init(_ a:[CGFloat]) {
        self.init(m11:a[0],m12:a[1],m13:a[2],m14:a[3],m21:a[4],m22:a[5],m23:a[6],m24:a[7],
                  m31:a[8],m32:a[9],m33:a[10],m34:a[11],m41:a[12],m42:a[13],m43:a[14],m44:a[15])
    }
    var entries:[CGFloat] { [m11,m12,m13,m14,m21,m22,m23,m24,m31,m32,m33,m34,m41,m42,m43,m44] }
}

public let CATransform3DIdentity = CATransform3D(m11:1,m22:1,m33:1,m44:1)
public func CATransform3DIsIdentity(_ t:CATransform3D) -> Bool { t == CATransform3DIdentity }
public func CATransform3DEqualToTransform(_ a:CATransform3D,_ b:CATransform3D) -> Bool { a == b }
public func CATransform3DIsAffine(_ t:CATransform3D) -> Bool {
    CATransform3DMakeAffineTransform(CATransform3DGetAffineTransform(t)) == t
}
public func CATransform3DMakeAffineTransform(_ t:CGAffineTransform) -> CATransform3D {
    CATransform3D(m11:t.a,m12:t.b,m21:t.c,m22:t.d,m33:1,m41:t.tx,m42:t.ty,m44:1)
}
public func CATransform3DGetAffineTransform(_ t:CATransform3D) -> CGAffineTransform {
    CGAffineTransform(a:t.m11,b:t.m12,c:t.m21,d:t.m22,tx:t.m41,ty:t.m42)
}
public func CATransform3DMakeTranslation(_ x:CGFloat,_ y:CGFloat,_ z:CGFloat) -> CATransform3D {
    CATransform3D(m11:1,m22:1,m33:1,m41:x,m42:y,m43:z,m44:1)
}
public func CATransform3DMakeScale(_ x:CGFloat,_ y:CGFloat,_ z:CGFloat) -> CATransform3D {
    CATransform3D(m11:x,m22:y,m33:z,m44:1)
}
public func CATransform3DMakeRotation(_ angle:CGFloat,_ x:CGFloat,_ y:CGFloat,_ z:CGFloat) -> CATransform3D {
    let n = hypot(x,hypot(y,z))
    guard n > 0 else { return CATransform3DIdentity }
    let a=x/n, b=y/n, c=z/n, cs=cos(angle), s=sin(angle), u=1-cs
    return CATransform3D(m11:a*a*u+cs,m12:a*b*u+c*s,m13:a*c*u-b*s,
                         m21:b*a*u-c*s,m22:b*b*u+cs,m23:b*c*u+a*s,
                         m31:c*a*u+b*s,m32:c*b*u-a*s,m33:c*c*u+cs,m44:1)
}
public func CATransform3DConcat(_ a:CATransform3D,_ b:CATransform3D) -> CATransform3D {
    let p=a.entries, q=b.entries
    var m = [CGFloat](repeating:0,count:16)
    for i in 0..<4 {
        for j in 0..<4 {
            for k in 0..<4 { m[i*4+j] += p[i*4+k]*q[k*4+j] }
        }
    }
    return CATransform3D(m)
}
public func CATransform3DTranslate(_ t:CATransform3D,_ x:CGFloat,_ y:CGFloat,_ z:CGFloat) -> CATransform3D {
    CATransform3DConcat(CATransform3DMakeTranslation(x,y,z),t)
}
public func CATransform3DScale(_ t:CATransform3D,_ x:CGFloat,_ y:CGFloat,_ z:CGFloat) -> CATransform3D {
    CATransform3DConcat(CATransform3DMakeScale(x,y,z),t)
}
public func CATransform3DRotate(_ t:CATransform3D,_ angle:CGFloat,_ x:CGFloat,_ y:CGFloat,_ z:CGFloat) -> CATransform3D {
    CATransform3DConcat(CATransform3DMakeRotation(angle,x,y,z),t)
}
public func CATransform3DInvert(_ t:CATransform3D) -> CATransform3D {
    var a=t.entries, b=CATransform3DIdentity.entries
    for i in 0..<4 {
        var row=i
        for j in i..<4 where abs(a[j*4+i]) > abs(a[row*4+i]) { row=j }
        let d=a[row*4+i]
        if d == 0 { return t }
        for j in 0..<4 {
            a.swapAt(i*4+j,row*4+j); b.swapAt(i*4+j,row*4+j)
            a[i*4+j] /= d; b[i*4+j] /= d
        }
        for k in 0..<4 where i != k {
            let f=a[k*4+i]
            for j in 0..<4 { a[k*4+j] -= f*a[i*4+j]; b[k*4+j] -= f*b[i*4+j] }
        }
    }
    return CATransform3D(b)
}

public extension NSValue {
    convenience init(cgPoint value:CGPoint) { self.init(point:value) }
    convenience init(cgSize value:CGSize) { self.init(size:value) }
    convenience init(cgRect value:CGRect) { self.init(rect:value) }
    var cgPointValue:CGPoint { pointValue }
    var cgSizeValue:CGSize { sizeValue }
    var cgRectValue:CGRect { rectValue }
    convenience init(caTransform3D value:CATransform3D) {
        var v = value
        // Linux Foundation accepts homogeneous C arrays but traps on struct encodings.
        self.init(bytes:&v,objCType:"[16d]")
    }
    var caTransform3DValue:CATransform3D {
        var v = CATransform3DIdentity
        if String(cString:objCType) == "[16d]" { getValue(&v) }
        return v
    }
}
