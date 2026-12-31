#pragma once
#import <CoreGraphics/CoreGraphics.h>
@interface CAEmitterBehavior : NSObject
@property(nonatomic,readonly) NSString *type;
+ (instancetype)behaviorWithType:(NSString *)type;
@end
@interface CALayer : NSObject
@property(nonatomic,copy) NSString *cornerCurve;
@property(nonatomic,weak) id delegate;
@property(nonatomic,copy) NSArray *filters, *sublayers;
@property(nonatomic) CGFloat cornerRadius, borderWidth;
@property(nonatomic) BOOL masksToBounds;
@end
@interface CATransaction : NSObject
+ (void)flush;
@end
#define kCACornerCurveContinuous @"continuous"
#define kCAMediaTimingFunctionLinear @"linear"
typedef struct { float minimum, maximum, preferred; } CAFrameRateRange;
static inline CAFrameRateRange CAFrameRateRangeMake(float a,float b,float c) { return (CAFrameRateRange){a,b,c}; }
@interface CAMediaTimingFunction : NSObject
@property(nonatomic,copy) NSString *name;
- (instancetype)initWithControlPoints:(float)a :(float)b :(float)c :(float)d;
+ (instancetype)functionWithName:(NSString *)name;
@end
@interface CAAnimation : NSObject
@property(nonatomic) double duration, beginTime, speed, repeatCount, timeOffset;
@property(nonatomic) BOOL autoreverses;
@property(nonatomic,getter=isRemovedOnCompletion) BOOL removedOnCompletion;
@property(nonatomic,copy) NSString *fillMode;
@property(nonatomic,weak) id delegate;
@property(nonatomic,strong) CAMediaTimingFunction *timingFunction;
@property(nonatomic) CAFrameRateRange preferredFrameRateRange;
@property(nonatomic,strong) NSNumber *highFrameRateReason;
@end
@interface CAPropertyAnimation : CAAnimation
@property(nonatomic,copy) NSString *keyPath;
+ (instancetype)animationWithKeyPath:(NSString *)key;
@end
@interface CABasicAnimation : CAPropertyAnimation
@property(nonatomic,strong) id fromValue, toValue, byValue;
@property(nonatomic) BOOL additive;
@end
@interface CASpringAnimation : CABasicAnimation
@property(nonatomic) CGFloat mass, stiffness, damping, initialVelocity;
@property(nonatomic) BOOL allowsOverdamping;
@property(nonatomic,readonly) double settlingDuration;
@end
