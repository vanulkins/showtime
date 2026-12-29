#pragma once
#import <QuartzCore/QuartzCore.h>
#import <dispatch/dispatch.h>
#include <stdbool.h>

typedef struct { CGFloat top, left, bottom, right; } UIEdgeInsets;
static const UIEdgeInsets UIEdgeInsetsZero = {0,0,0,0};
static inline UIEdgeInsets UIEdgeInsetsMake(CGFloat t, CGFloat l, CGFloat b, CGFloat r) {
    return (UIEdgeInsets){t,l,b,r};
}
@interface UIColor : NSObject
@property(nonatomic, readonly) NSArray *components;
+ (instancetype)colorWithRed:(CGFloat)r green:(CGFloat)g blue:(CGFloat)b alpha:(CGFloat)a;
+ (instancetype)colorWithWhite:(CGFloat)w alpha:(CGFloat)a;
+ (instancetype)whiteColor;
+ (instancetype)blackColor;
+ (instancetype)clearColor;
+ (instancetype)redColor;
+ (instancetype)greenColor;
+ (instancetype)blueColor;
@end

#ifndef __unused
#define __unused __attribute__((unused))
#endif
@interface UIResponder : NSObject
@property(nonatomic,weak) UIResponder *nextResponder;
@end
@class UIWindow, UIGestureRecognizer, UINavigationController;
@interface UIView : UIResponder
@property(nonatomic,readonly) UIWindow *window;
@property(nonatomic) BOOL opaque;
@property(nonatomic,copy) NSArray<UIGestureRecognizer *> *gestureRecognizers;
- (BOOL)drawViewHierarchyInRect:(CGRect)rect afterScreenUpdates:(BOOL)updated;
@property(nonatomic) CGAffineTransform transform;
+ (void)animateWithDuration:(double)duration animations:(void (^)(void))changes;
@property(nonatomic) CGRect frame, bounds;
@property(nonatomic) CGPoint center;
@property(nonatomic) CGFloat alpha;
@property(nonatomic) BOOL clipsToBounds, userInteractionEnabled;
@property(nonatomic, getter=isHidden) BOOL hidden;
@property(nonatomic, strong) UIColor *backgroundColor;
@property(nonatomic, readonly) CALayer *layer;
@property(nonatomic, readonly) NSArray<UIView *> *subviews;
@property(nonatomic, weak, readonly) UIView *superview;
- (instancetype)initWithFrame:(CGRect)frame;
- (void)addSubview:(UIView *)view;
- (void)removeFromSuperview;
- (void)layoutSubviews;
- (void)layoutIfNeeded;
- (UIView *)hitTest:(CGPoint)p withEvent:(id)event;
@end
typedef NS_ENUM(NSInteger, NSTextAlignment) {
    NSTextAlignmentLeft, NSTextAlignmentCenter, NSTextAlignmentRight
};
@interface UIFont : NSObject
@property(nonatomic,readonly) CGFloat pointSize;
@property(nonatomic,readonly) NSString *weight;
+ (instancetype)systemFontOfSize:(CGFloat)size;
+ (instancetype)boldSystemFontOfSize:(CGFloat)size;
@end
@interface UILabel : UIView
@property(nonatomic,copy) NSString *text;
@property(nonatomic,strong) UIFont *font;
@property(nonatomic,strong) UIColor *textColor;
@property(nonatomic) NSTextAlignment textAlignment;
@end
typedef NS_OPTIONS(NSUInteger, UIControlEvents) {
    UIControlEventTouchDown = 1, UIControlEventTouchUpInside = 64, UIControlEventValueChanged = 4096
};
@interface UIControl : UIView
@property(nonatomic, getter=isEnabled) BOOL enabled;
- (void)addTarget:(id)target action:(SEL)action forControlEvents:(UIControlEvents)events;
- (void)sendActionsForControlEvents:(UIControlEvents)events;
@end
@interface UIButton : UIControl
@property(nonatomic) BOOL adjustsImageWhenHighlighted, adjustsImageWhenDisabled;
@property(nonatomic) UIEdgeInsets contentEdgeInsets, imageEdgeInsets, titleEdgeInsets;
@end
@interface UIImage : NSObject
@property(nonatomic) CGSize size;
@property(nonatomic,copy) NSString *stAsset;
+ (instancetype)imageNamed:(NSString *)name inBundle:(NSBundle *)bundle compatibleWithTraitCollection:(id)traits;
+ (instancetype)imageNamed:(NSString *)name;
@end
@interface UIBarItem : NSObject
@property(nonatomic,copy) NSString *title;
@property(nonatomic,strong) UIImage *image;
@property(nonatomic,getter=isEnabled) BOOL enabled;
@end
typedef NS_ENUM(NSInteger, UIBarButtonItemStyle) { UIBarButtonItemStylePlain, UIBarButtonItemStyleDone = 2 };
@interface UIBarButtonItem : UIBarItem
@property(nonatomic,weak) id target;
@property(nonatomic) SEL action;
- (instancetype)initWithTitle:(NSString *)title style:(UIBarButtonItemStyle)style target:(id)target action:(SEL)action;
@end
@interface UINavigationItem : NSObject
@property(nonatomic,copy) NSString *title;
@property(nonatomic,strong) UIView *titleView;
@property(nonatomic,strong) UIBarButtonItem *leftBarButtonItem, *rightBarButtonItem, *backBarButtonItem;
@property(nonatomic,copy) NSArray<UIBarButtonItem *> *rightBarButtonItems;
- (void)setLeftBarButtonItem:(UIBarButtonItem *)item animated:(BOOL)animated;
- (void)setRightBarButtonItem:(UIBarButtonItem *)item animated:(BOOL)animated;
- (void)setRightBarButtonItems:(NSArray<UIBarButtonItem *> *)items animated:(BOOL)animated;
@end
@interface UITabBarItem : UIBarItem
@property(nonatomic,copy) NSString *badgeValue;
@property(nonatomic,strong) UIImage *selectedImage;
@end
typedef NS_ENUM(NSInteger, UIBlurEffectStyle) { UIBlurEffectStyleRegular=4, UIBlurEffectStyleSystemUltraThinMaterialLight=11, UIBlurEffectStyleSystemUltraThinMaterialDark=16 };
@interface UIBlurEffect : NSObject
+ (instancetype)effectWithStyle:(UIBlurEffectStyle)style;
@property(nonatomic) UIBlurEffectStyle style;
@end
@interface UIImageView : UIView
@property(nonatomic,strong) UIImage *image;
@end
@interface UITextField : UIControl
@property(nonatomic) BOOL secureTextEntry;
@property(nonatomic,copy) NSString *text;
@end
@interface UIMenuItem : NSObject
@property(nonatomic,copy) NSString *title;
@property(nonatomic) SEL action;
- (instancetype)initWithTitle:(NSString *)title action:(SEL)action;
@end
@interface UIMenuController : NSObject
+ (instancetype)sharedMenuController;
@property(nonatomic,copy) NSArray<UIMenuItem *> *menuItems;
@end
typedef NSInteger UIStatusBarStyle, UIStatusBarAnimation;
typedef NS_ENUM(NSInteger, UIInterfaceOrientation) { UIInterfaceOrientationPortrait=1,UIInterfaceOrientationPortraitUpsideDown,UIInterfaceOrientationLandscapeRight,UIInterfaceOrientationLandscapeLeft };
#define UIDeviceOrientationDidChangeNotification @"UIDeviceOrientationDidChangeNotification"
@interface UIScreen : NSObject
+ (instancetype)mainScreen;
@property(nonatomic) CGRect bounds;
@property(nonatomic) CGFloat scale;
@property(nonatomic) NSInteger maximumFramesPerSecond;
@end
typedef NSUInteger UIInterfaceOrientationMask;
#define UIInterfaceOrientationMaskPortrait (1 << UIInterfaceOrientationPortrait)
#define UIWindowLevelStatusBar 1000
typedef NS_ENUM(NSInteger, UISceneActivationState) { UISceneActivationStateForegroundActive };
@interface UIScene : NSObject
@property(nonatomic) UISceneActivationState activationState;
@end
@interface UIWindowScene : UIScene @end
@class UIViewController;
@interface UIWindow : UIView
@property(nonatomic) CGFloat windowLevel;
@property(nonatomic,strong) UIViewController *rootViewController;
@property(nonatomic,strong) UIWindowScene *windowScene;
@end
@interface UIViewController : UIResponder
@property(nonatomic,weak) UIViewController *parentViewController;
@property(nonatomic,weak) UINavigationController *navigationController;
@property(nonatomic) BOOL extendedLayoutIncludesOpaqueBars;
- (instancetype)initWithNibName:(NSString *)name bundle:(NSBundle *)bundle;
- (void)presentViewController:(UIViewController *)controller animated:(BOOL)animated completion:(void (^)(void))completion;
- (void)dismissViewControllerAnimated:(BOOL)animated completion:(void (^)(void))completion;
@property(nonatomic,strong) UIView *view;
@property(nonatomic,weak) UIViewController *presentingViewController;
@property(nonatomic,strong) UIViewController *presentedViewController;
@property(nonatomic,readonly) UINavigationItem *navigationItem;
- (void)loadView;
- (void)viewDidLoad;
@end
@interface UINavigationController : UIViewController @end
@interface UIApplication : UIResponder
@property(nonatomic,copy) NSSet<UIScene *> *connectedScenes;
@property(nonatomic) UIStatusBarStyle statusBarStyle;
@property(nonatomic) BOOL statusBarHidden;
- (void)setStatusBarStyle:(UIStatusBarStyle)style animated:(BOOL)animated;
- (void)setStatusBarHidden:(BOOL)hidden withAnimation:(UIStatusBarAnimation)animation;
+ (instancetype)sharedApplication;
@property(nonatomic,copy) NSArray<UIWindow *> *windows;
@end
@interface CADisplayLink : NSObject
@property(nonatomic) CAFrameRateRange preferredFrameRateRange;
@end
@interface UIFocusSystem : NSObject @end
@interface UIEvent : NSObject @end
@interface UIGestureRecognizer : NSObject
@property(nonatomic) BOOL delaysTouchesBegan;
@property(nonatomic,getter=isEnabled) BOOL enabled;
@end
@interface UIScrollView : UIView
@property(nonatomic) CGPoint contentOffset;
@property(nonatomic) CGSize contentSize;
@end
@interface UITextView : UIScrollView
@property(nonatomic) NSRange selectedRange;
- (void)unmarkText;
@property(nonatomic,copy) NSString *text;
@end
