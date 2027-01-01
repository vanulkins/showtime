@_exported import Foundation
#if os(Linux)
public struct CGAffineTransform: Equatable {
    public var a,b,c,d,tx,ty: CGFloat
    public init(a: CGFloat, b: CGFloat, c: CGFloat, d: CGFloat, tx: CGFloat, ty: CGFloat) {
        self.a=a; self.b=b; self.c=c; self.d=d; self.tx=tx; self.ty=ty
    }
    public static let identity = CGAffineTransform(a:1,b:0,c:0,d:1,tx:0,ty:0)
    public init(scaleX: CGFloat,y: CGFloat) { self.init(a:scaleX,b:0,c:0,d:y,tx:0,ty:0) }
    public init(translationX: CGFloat,y: CGFloat) { self.init(a:1,b:0,c:0,d:1,tx:translationX,ty:y) }
    public init(rotationAngle t: CGFloat) { self.init(a:cos(t),b:sin(t),c:-sin(t),d:cos(t),tx:0,ty:0) }
    public func inverted() -> Self {
        let v = a*d-b*c
        guard v != 0 else { return self }
        return Self(a:d/v,b:-b/v,c:-c/v,d:a/v,tx:(c*ty-d*tx)/v,ty:(b*tx-a*ty)/v)
    }
}
public struct CGVector: Equatable {
    public var dx: CGFloat
    public var dy: CGFloat
    public init(dx: CGFloat, dy: CGFloat) { self.dx=dx; self.dy=dy }
    public init() { self.init(dx:0,dy:0) }
    public static let zero = CGVector(dx:0,dy:0)
}
extension CGPoint {
    public func applying(_ t: CGAffineTransform) -> Self {
        Self(x:t.a*x+t.c*y+t.tx,y:t.b*x+t.d*y+t.ty)
    }
}
#endif
