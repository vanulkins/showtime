#pragma once
#import <Foundation/Foundation.h>
typedef NSPoint CGPoint;
typedef NSSize CGSize;
typedef NSRect CGRect;
#define CGPointMake NSMakePoint
#define CGSizeMake NSMakeSize
#define CGRectMake NSMakeRect
#define CGRectZero NSZeroRect
#define CGPointZero NSZeroPoint
#define CGSizeZero NSZeroSize
#define CGRectGetMinX NSMinX
#define CGRectGetMinY NSMinY
#define CGRectGetMidX NSMidX
#define CGRectGetMidY NSMidY
#define CGRectGetMaxX NSMaxX
#define CGRectGetMaxY NSMaxY
#define CGRectGetWidth NSWidth
#define CGRectGetHeight NSHeight
#define CGRectInset NSInsetRect
#define CGRectOffset NSOffsetRect
#define CGRectContainsPoint NSPointInRect
@interface NSValue (PointConversion)
+ (NSValue *)valueWithCGPoint:(CGPoint)point;
@property(nonatomic, readonly) CGPoint CGPointValue;
@end
typedef const void *CFTypeRef;
static const CGAffineTransform CGAffineTransformIdentity = {1,0,0,1,0,0};
static inline CGAffineTransform CGAffineTransformRotate(CGAffineTransform t,CGFloat a) {
    double c=cos(a), s=sin(a);
    return (CGAffineTransform){t.a*c+t.c*s,t.b*c+t.d*s,t.c*c-t.a*s,t.d*c-t.b*s,t.tx,t.ty};
}
