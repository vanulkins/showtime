#import "Bridge.h"
#import <AsyncDisplayKit/ASDisplayNode.h>
#import <objc/runtime.h>

@implementation CALayer @end

int st_known_class(const char *name) {
    return objc_getClass(name) != Nil;
}

int st_object_factory(const char *name, const char *method) {
    @autoreleasepool {
        Class cls=objc_getClass(name);
        SEL action=sel_registerName(method);
        if (!cls || ![cls respondsToSelector:action]) return 0;
        NSMethodSignature *sig=[cls methodSignatureForSelector:action];
        return sig && sig.numberOfArguments==3 && sig.methodReturnType[0]=='@'
            && [sig getArgumentTypeAtIndex:2][0]=='@';
    }
}

void *st_call_object_factory(const char *name, const char *method, void *peer, const char *text) {
    @autoreleasepool {
        if (!st_object_factory(name,method)) return NULL;
        Class cls=objc_getClass(name);
        SEL action=sel_registerName(method);
        NSInvocation *inv=[NSInvocation invocationWithMethodSignature:[cls methodSignatureForSelector:action]];
        inv.target=cls;
        inv.selector=action;
        id input=text ? [NSString stringWithUTF8String:text] : (__bridge id)peer;
        [inv setArgument:&input atIndex:2];
        [inv invoke];
        __unsafe_unretained id result;
        [inv getReturnValue:&result];
        return (__bridge_retained void *)result;
    }
}

@implementation CAEmitterBehavior {
    NSMutableDictionary *_parameters;
}
+ (instancetype)behaviorWithType:(NSString *)type {
    CAEmitterBehavior *result=[self new];
    result->_parameters=[NSMutableDictionary dictionary];
    result->_type=[type copy];
    return result;
}
- (id)valueForUndefinedKey:(NSString *)key { return _parameters[key]; }
- (void)setValue:(id)value forUndefinedKey:(NSString *)key {
    if (value) _parameters[key]=value;
    else [_parameters removeObjectForKey:key];
}
@end

void *st_view_layer(void *handle) {
    UIView *view=(__bridge UIView *)handle;
    return (__bridge_retained void *)view.layer;
}

void st_view_geometry(void *handle, double *f, int write) {
    UIView *v=(__bridge UIView *)handle;
    if (write) {
        v.frame=CGRectMake(f[0],f[1],f[2],f[3]);
        v.bounds=CGRectMake(f[4],f[5],f[2],f[3]);
        v.alpha=f[6]; v.hidden=f[7]!=0; v.clipsToBounds=f[8]!=0; v.userInteractionEnabled=f[9]!=0;
    } else {
        CGRect r=v.frame;
        f[0]=r.origin.x; f[1]=r.origin.y; f[2]=r.size.width; f[3]=r.size.height;
        f[4]=v.bounds.origin.x; f[5]=v.bounds.origin.y;
        f[6]=v.alpha; f[7]=v.hidden; f[8]=v.clipsToBounds; f[9]=v.userInteractionEnabled;
    }
}

void st_layer_geometry(void *handle, double *f, int write) {
    @autoreleasepool {
        CALayer *l=(__bridge CALayer *)handle;
        if (write) {
            l.cornerRadius=f[0]; l.borderWidth=f[1]; l.masksToBounds=f[2]!=0;
            l.cornerCurve=f[3]!=0 ? @"continuous" : @"circular";
        } else {
            f[0]=l.cornerRadius; f[1]=l.borderWidth; f[2]=l.masksToBounds;
            f[3]=[l.cornerCurve isEqualToString:@"continuous"];
        }
    }
}
@implementation UIColor
+ (instancetype)colorWithRed:(CGFloat)r green:(CGFloat)g blue:(CGFloat)b alpha:(CGFloat)a {
    UIColor *color = [self new];
    color->_components = @[@(r),@(g),@(b),@(a)];
    return color;
}
+ (instancetype)colorWithWhite:(CGFloat)w alpha:(CGFloat)a {
    return [self colorWithRed:w green:w blue:w alpha:a];
}
+ (instancetype)whiteColor { return [self colorWithWhite:1 alpha:1]; }
+ (instancetype)blackColor { return [self colorWithWhite:0 alpha:1]; }
+ (instancetype)clearColor { return [self colorWithWhite:0 alpha:0]; }
+ (instancetype)redColor { return [self colorWithRed:1 green:0 blue:0 alpha:1]; }
+ (instancetype)greenColor { return [self colorWithRed:0 green:1 blue:0 alpha:1]; }
+ (instancetype)blueColor { return [self colorWithRed:0 green:0 blue:1 alpha:1]; }
@end

@implementation UIView {
    NSMutableArray *_children;
}
@synthesize frame = _frame, bounds = _bounds;
- (instancetype)init { return [self initWithFrame:CGRectZero]; }
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super init])) {
        _frame = frame;
        _bounds.size = frame.size;
        _alpha = 1;
        _userInteractionEnabled = YES;
        _layer = [CALayer new];
        _children = [NSMutableArray new];
    }
    return self;
}
- (void)setFrame:(CGRect)frame { _frame = frame; _bounds.size = frame.size; }
- (void)setBounds:(CGRect)b {
    CGPoint center = self.center;
    _bounds = b;
    _frame.size = b.size;
    self.center = center;
}
- (CGPoint)center { return CGPointMake(NSMidX(_frame), NSMidY(_frame)); }
- (void)setCenter:(CGPoint)p {
    _frame.origin = CGPointMake(p.x - NSWidth(_frame)/2, p.y - NSHeight(_frame)/2);
}
- (NSArray *)subviews { return [_children copy]; }
- (void)addSubview:(UIView *)view {
    for (UIView *p = self; p; p = p.superview) NSParameterAssert(p != view);
    [view removeFromSuperview];
    view->_superview = self;
    [_children addObject:view];
}
- (void)removeFromSuperview {
    UIView *parent = self.superview;
    if (parent) [parent->_children removeObjectIdenticalTo:self];
    _superview = nil;
}
- (UIWindow *)window {
    for (UIView *p=self;p;p=p.superview) if ([p isKindOfClass:UIWindow.class]) return (UIWindow *)p;
    return nil;
}
+ (void)animateWithDuration:(double)duration animations:(void (^)(void))changes { changes(); }
- (BOOL)drawViewHierarchyInRect:(CGRect)rect afterScreenUpdates:(BOOL)updated { return NO; }
- (void)layoutSubviews {}
- (void)layoutIfNeeded {
    [self layoutSubviews];
    for (UIView *v in self.subviews) [v layoutIfNeeded];
}
- (UIView *)hitTest:(CGPoint)p withEvent:(id)event {
    if (!_userInteractionEnabled || self.hidden || _alpha <= .01 || !NSPointInRect(p,_bounds)) return nil;
    for (UIView *v in [_children reverseObjectEnumerator]) {
        CGPoint q = CGPointMake(p.x - NSMinX(v.frame) + NSMinX(v.bounds),p.y - NSMinY(v.frame) + NSMinY(v.bounds));
        UIView *hit = [v hitTest:q withEvent:event];
        if (hit) return hit;
    }
    return self;
}
- (NSDictionary *)stTree {
    NSMutableArray *children = [NSMutableArray new];
    for (UIView *v in _children) [children addObject:[v stTree]];
    NSMutableDictionary *tree = [@{
        @"type":NSStringFromClass(self.class),
        @"frame":@[@(_frame.origin.x),@(_frame.origin.y),@(_frame.size.width),@(_frame.size.height)],
        @"origin":@[@(_bounds.origin.x),@(_bounds.origin.y)],
        @"hidden":@(self.hidden), @"alpha":@(_alpha), @"clip":@(_clipsToBounds || _layer.masksToBounds),
        @"radius":@(_layer.cornerRadius), @"border":@(_layer.borderWidth), @"children":children
    } mutableCopy];
    if (_backgroundColor) tree[@"fill"] = _backgroundColor.components;
    if ([self isKindOfClass:UIImageView.class] && ((UIImageView *)self).image.stAsset) {
        tree[@"asset"] = ((UIImageView *)self).image.stAsset;
        tree[@"mode"] = @"scaleAspectFit";
    }
    if ([self isKindOfClass:UILabel.class]) {
        UILabel *label = (UILabel *)self;
        tree[@"text"] = label.text ?: @"";
        tree[@"fontSize"] = @(label.font.pointSize);
        tree[@"weight"] = label.font.weight;
        tree[@"color"] = label.textColor.components;
        tree[@"alignment"] = @[@"left",@"center",@"right"][label.textAlignment];
    }
    return tree;
}
@end

@implementation UIFont
+ (instancetype)systemFontOfSize:(CGFloat)size {
    UIFont *font = [self new];
    font->_pointSize = size;
    font->_weight = @"Regular";
    return font;
}
+ (instancetype)boldSystemFontOfSize:(CGFloat)size {
    UIFont *font = [self systemFontOfSize:size];
    font->_weight = @"Bold";
    return font;
}
@end
@implementation UILabel
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.userInteractionEnabled = NO;
        _font = [UIFont systemFontOfSize:17];
        _textColor = UIColor.blackColor;
    }
    return self;
}
@end

static BOOL invoke(id target, SEL action, id sender) {
    NSMethodSignature *sig = [target methodSignatureForSelector:action];
    if (!sig || sig.numberOfArguments > (sender ? 3 : 2) || strcmp(sig.methodReturnType,"v")) return NO;
    NSInvocation *call = [NSInvocation invocationWithMethodSignature:sig];
    call.selector = action;
    if (sig.numberOfArguments == 3) {
        if (*[sig getArgumentTypeAtIndex:2] != '@') return NO;
        [call setArgument:&sender atIndex:2];
    }
    [call invokeWithTarget:target];
    return YES;
}
@implementation UIControl {
    NSMutableArray *_handlers;
}
- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        _enabled = YES;
        _handlers = [NSMutableArray new];
    }
    return self;
}
- (void)addTarget:(id)target action:(SEL)action forControlEvents:(UIControlEvents)events {
    __weak id receiver = target;
    [_handlers addObject:[^(UIControl *sender, UIControlEvents current){
        if (events & current) invoke(receiver, action, sender);
    } copy]];
}
- (void)sendActionsForControlEvents:(UIControlEvents)events {
    for (void (^block)(UIControl *, UIControlEvents) in [_handlers copy]) block(self, events);
}
@end
@implementation UIButton @end
@implementation UIImage
+ (instancetype)imageNamed:(NSString *)name inBundle:(NSBundle *)bundle compatibleWithTraitCollection:(id)traits {
    UIImage *image = [self new];
    image.stAsset = name;
    return image;
}
+ (instancetype)imageNamed:(NSString *)name { return [self imageNamed:name inBundle:nil compatibleWithTraitCollection:nil]; }
@end
@implementation UIBarItem
- (instancetype)init { if ((self = [super init])) _enabled = YES; return self; }
@end
@implementation UIBarButtonItem
- (instancetype)initWithTitle:(NSString *)title style:(UIBarButtonItemStyle)style target:(id)target action:(SEL)action {
    if ((self = [super init])) { self.title = title; self.target = target; self.action = action; }
    return self;
}
@end
@implementation UINavigationItem
- (void)setLeftBarButtonItem:(UIBarButtonItem *)item animated:(BOOL)animated { _leftBarButtonItem = item; }
- (void)setRightBarButtonItem:(UIBarButtonItem *)item animated:(BOOL)animated { _rightBarButtonItem = item; }
- (void)setRightBarButtonItems:(NSArray *)items animated:(BOOL)animated { _rightBarButtonItems = [items copy]; }
@end
@implementation UITabBarItem @end
@implementation ASDisplayNode {
    NSMutableArray<ASDisplayNode *> *_nodes;
    ASDisplayNodeViewBlock _factory;
    UIView *_backing;
    BOOL _needsLayout;
}
- (instancetype)init { return [self initWithViewBlock:^{ return [UIView new]; }]; }
- (instancetype)initWithViewBlock:(ASDisplayNodeViewBlock)block {
    if ((self = [super init])) {
        _factory = [block copy];
        _nodes = [NSMutableArray new];
        _needsLayout = YES;
    }
    return self;
}
- (UIView *)view {
    if (!_backing) {
        _backing = _factory();
        _factory = nil;
        for (ASDisplayNode *n in self.subnodes) [_backing addSubview:n.view];
        [self didLoad];
    }
    return _backing;
}
- (void)didLoad {}
- (BOOL)isNodeLoaded { return _backing != nil; }
- (NSArray *)subnodes { return [_nodes copy]; }
- (void)addSubnode:(ASDisplayNode *)node {
    for (ASDisplayNode *n = self; n; n = n.supernode)
        NSParameterAssert(n != node);
    [node removeFromSupernode];
    node->_supernode = self;
    [_nodes addObject:node];
    if (_backing) [_backing addSubview:node.view];
    [self setNeedsLayout];
}
- (void)removeFromSupernode {
    ASDisplayNode *parent = self.supernode;
    if (!parent) return;
    [parent->_nodes removeObjectIdenticalTo:self];
    _supernode = nil;
    [_backing removeFromSuperview];
    [parent setNeedsLayout];
}
- (CALayer *)layer { return self.view.layer; }
- (CGRect)frame { return self.view.frame; }
- (void)setFrame:(CGRect)frame { self.view.frame = frame; [self setNeedsLayout]; }
- (CGRect)bounds { return self.view.bounds; }
- (void)setBounds:(CGRect)b { self.view.bounds = b; [self setNeedsLayout]; }
- (CGPoint)position { return self.view.center; }
- (void)setPosition:(CGPoint)value { self.view.center = value; }
- (CGFloat)cornerRadius { return self.layer.cornerRadius; }
- (void)setCornerRadius:(CGFloat)r { self.layer.cornerRadius = r; }
- (CGFloat)alpha { return self.view.alpha; }
- (void)setAlpha:(CGFloat)a { self.view.alpha = a; }
- (UIColor *)backgroundColor { return self.view.backgroundColor; }
- (void)setBackgroundColor:(UIColor *)c { self.view.backgroundColor = c; }
- (BOOL)isHidden { return self.view.hidden; }
- (void)setHidden:(BOOL)value { self.view.hidden = value; }
- (BOOL)clipsToBounds { return self.view.clipsToBounds; }
- (void)setClipsToBounds:(BOOL)value { self.view.clipsToBounds = value; }
- (BOOL)userInteractionEnabled { return self.view.userInteractionEnabled; }
- (void)setUserInteractionEnabled:(BOOL)value { self.view.userInteractionEnabled = value; }
- (void)setNeedsLayout { _needsLayout = YES; }
- (void)layout {}
- (void)layoutIfNeeded {
    (void)self.view;
    if (_needsLayout) {
        _needsLayout = NO;
        [self layout];
    }
    for (ASDisplayNode *node in self.subnodes) [node layoutIfNeeded];
}
@end

// Pass retained opaque handles and copied UTF-8 across the C ABI, never Foundation objects.
static char *json(id obj) {
    NSData *data = [NSJSONSerialization dataWithJSONObject:obj options:0 error:NULL];
    return data ? strdup([[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] UTF8String]) : NULL;
}
static UIView *viewFor(id obj) {
    if ([obj isKindOfClass:UIViewController.class]) return [obj view];
    if ([obj isKindOfClass:ASDisplayNode.class]) { [obj layoutIfNeeded]; return [obj view]; }
    return [obj isKindOfClass:UIView.class] ? obj : nil;
}
void *st_create(const char *className) {
    @autoreleasepool { return (__bridge_retained void *)[NSClassFromString(@(className)) new]; }
}
void st_release(void *handle) { @autoreleasepool { (void)(__bridge_transfer id)handle; } }
void *st_json_dictionary(const char *json) {
    if (!json || !json[0]) return NULL;
    NSData *data=[NSData dataWithBytes:json length:strlen(json)];
    id object=[NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
    if (![object isKindOfClass:[NSArray class]]) return NULL;
    NSMutableDictionary *dictionary=[NSMutableDictionary dictionary];
    for (NSArray *pair in (NSArray *)object) {
        if ([pair isKindOfClass:[NSArray class]] && pair.count==2) {
            dictionary[pair[0]]=pair[1];
        }
    }
    return (__bridge_retained void *)dictionary;
}
int st_send(void *handle, const char *selector) {
    @autoreleasepool { return invoke((__bridge id)handle, NSSelectorFromString(@(selector)), nil); }
}
int st_set(void *handle, const char *key, const char *json) {
    @autoreleasepool {
        NSData *data = [NSData dataWithBytes:json length:strlen(json)];
        NSArray *items = [NSJSONSerialization JSONObjectWithData:data options:0 error:NULL];
        if (![items isKindOfClass:NSArray.class] || items.count != 1) return 0;
        @try { [(__bridge id)handle setValue:items[0]==NSNull.null ? nil:items[0] forKey:@(key)]; return 1; }
        @catch (NSException *exception) { return 0; }
    }
}
char *st_get(void *handle, const char *key) {
    @autoreleasepool {
        @try { return json(@[[(__bridge id)handle valueForKey:@(key)] ?: NSNull.null]); }
        @catch (NSException *exception) { return NULL; }
    }
}
char *st_tree(void *handle) {
    @autoreleasepool {
        UIView *view = viewFor((__bridge id)handle);
        [view layoutIfNeeded];
        return view ? json([view stTree]) : NULL;
    }
}
int st_tap(void *handle, double x, double y) {
    @autoreleasepool {
        UIView *root = viewFor((__bridge id)handle);
        [root layoutIfNeeded];
        id hit = [root hitTest:CGPointMake(x,y) withEvent:nil];
        if (![hit isKindOfClass:UIControl.class] || ![hit isEnabled]) return 0;
        [hit sendActionsForControlEvents:UIControlEventTouchDown];
        [hit sendActionsForControlEvents:UIControlEventTouchUpInside];
        return 1;
    }
}
void st_free(char *result) { free(result); }
@implementation NSValue (PointConversion)
+ (NSValue *)valueWithCGPoint:(CGPoint)p { return [self valueWithPoint:p]; }
- (CGPoint)CGPointValue { return self.pointValue; }
@end
@implementation CATransaction
// Mutations are applied synchronously by the CPU renderer.
+ (void)flush {}
@end
@implementation CAMediaTimingFunction {
    float _points[4];
}
+ (instancetype)functionWithName:(NSString *)name {
    CAMediaTimingFunction *f = [self new];
    f.name = name;
    return f;
}
- (instancetype)initWithControlPoints:(float)a :(float)b :(float)c :(float)d {
    if ((self = [super init])) {
        _points[0]=a; _points[1]=b; _points[2]=c; _points[3]=d;
    }
    return self;
}
@end
@implementation CAAnimation
- (instancetype)init {
    if ((self = [super init])) { _speed=1; _removedOnCompletion=YES; }
    return self;
}
@end
@implementation CAPropertyAnimation
+ (instancetype)animationWithKeyPath:(NSString *)key {
    CAPropertyAnimation *animation = [self new];
    animation.keyPath = key;
    return animation;
}
@end
@implementation CABasicAnimation @end
@implementation CASpringAnimation
- (instancetype)init {
    if ((self=[super init])) {
        _mass=1; _stiffness=100; _damping=10;
    }
    return self;
}
// Analytic unit displacement of a mass-spring-damper, sampled on the CPU.
- (double)_solveForInput:(double)u {
    const double t = fmax(0,u)*self.duration;
    const double w2 = self.stiffness/self.mass;
    double a = self.damping/(2*self.mass);
    if (!self.allowsOverdamping) a = fmin(a,sqrt(w2));
    const double delta = w2 - a*a;
    const double v = self.initialVelocity;
    if (fabs(delta)<1e-8) return 1-exp(-a*t)*(1+(a-v)*t);
    if (delta>0) {
        double w = sqrt(delta);
        return 1-exp(-a*t)*(cos(w*t)+(a-v)/w*sin(w*t));
    }
    double b=sqrt(-delta), c=(a+b-v)/(2*b);
    return 1-c*exp((-a+b)*t)-(1-c)*exp((-a-b)*t);
}
- (double)settlingDuration {
    double a=self.damping/(2*self.mass), w2=self.stiffness/self.mass;
    if (a<=0 || w2<=0) return INFINITY;
    if (a*a>w2) a=self.allowsOverdamping ? a-sqrt(a*a-w2) : sqrt(w2);
    return log(1000)/a;
}
@end
@implementation UIResponder @end
@implementation UIEvent @end
@implementation UITextField @end
@implementation UIImageView @end
@implementation UIBlurEffect
+ (instancetype)effectWithStyle:(UIBlurEffectStyle)style {
    UIBlurEffect *effect = [self new]; effect.style=style; return effect;
}
@end
@implementation UIMenuItem
- (instancetype)initWithTitle:(NSString *)title action:(SEL)action {
    if ((self=[super init])) { self.title=title; self.action=action; }
    return self;
}
@end
#define ST_SINGLETON(method) + (instancetype)method { static id obj; static dispatch_once_t once; dispatch_once(&once,^{ obj=[self new]; }); return obj; }
@implementation UIMenuController
ST_SINGLETON(sharedMenuController)
@end
@implementation UIScreen
ST_SINGLETON(mainScreen)
- (instancetype)init {
    if ((self=[super init])) {
        _bounds=CGRectMake(0,0,atoi(getenv("ST_WIDTH")?:"0"),atoi(getenv("ST_HEIGHT")?:"0"));
        _scale=atof(getenv("ST_SCALE")?:"1"); _maximumFramesPerSecond=60;
    }
    return self;
}
@end
@implementation UIScene @end
@implementation UIWindowScene @end
@implementation UIWindow
- (void)setRootViewController:(UIViewController *)controller {
    [_rootViewController.view removeFromSuperview];
    _rootViewController=controller;
    if (controller) { controller.view.frame=self.bounds; [self addSubview:controller.view]; }
}
@end
@implementation UIViewController
@synthesize view = _view;
- (instancetype)init { return [self initWithNibName:nil bundle:nil]; }
- (instancetype)initWithNibName:(NSString *)name bundle:(NSBundle *)bundle {
    NSParameterAssert(name==nil);
    if ((self=[super init])) _navigationItem=[UINavigationItem new];
    return self;
}
- (UIView *)view {
    if (!_view) { [self loadView]; [self viewDidLoad]; }
    return _view;
}
- (void)loadView { self.view = [[UIView alloc] initWithFrame:UIScreen.mainScreen.bounds]; }
- (void)viewDidLoad {}
- (void)presentViewController:(UIViewController *)vc animated:(BOOL)animated completion:(void (^)(void))done {
    self.presentedViewController=vc;
    vc.presentingViewController=self;
    vc.view.frame=self.view.bounds;
    [self.view addSubview:vc.view];
    if (done) done();
}
- (void)dismissViewControllerAnimated:(BOOL)animated completion:(void (^)(void))done {
    UIViewController *target=self.presentedViewController ?: self;
    [target.view removeFromSuperview];
    target.presentingViewController.presentedViewController=nil;
    target.presentingViewController=nil;
    if (done) done();
}
@end
@implementation UINavigationController @end
@implementation UIApplication
ST_SINGLETON(sharedApplication)
- (void)setStatusBarStyle:(UIStatusBarStyle)style animated:(BOOL)animated { self.statusBarStyle=style; }
- (void)setStatusBarHidden:(BOOL)hidden withAnimation:(UIStatusBarAnimation)animation { self.statusBarHidden=hidden; }
@end
@implementation CADisplayLink @end
@implementation UIFocusSystem @end
@implementation UIGestureRecognizer @end
@implementation UIScrollView
- (CGPoint)contentOffset { return self.bounds.origin; }
- (void)setContentOffset:(CGPoint)p { self.bounds=(CGRect){p,self.bounds.size}; }
@end
@implementation UITextView
- (void)unmarkText { self.selectedRange=NSMakeRange(self.selectedRange.location,0); }
@end

// Resolve the method using GNUstep's own calling convention. A Swift closure
// never calls an Objective-C IMP or treats a Swift class as an Objective-C Class.
void *st_class_object(const char *name) {
    return (__bridge_retained void *)objc_getClass(name);
}
int st_method_exists(void *target, const char *name) {
    @autoreleasepool {
        if (!target || !name) return 0;
        return [(__bridge id)target respondsToSelector:sel_registerName(name)];
    }
}

int st_method_invoke(void *target,const char *selector,const STInvocationArgument *args,
                     unsigned long count,void *output,unsigned long capacity,int object) {
    @autoreleasepool {
        if (!st_method_exists(target,selector)) return 0;
        id receiver=(__bridge id)target;
        SEL action=sel_registerName(selector);
        NSMethodSignature *sig=[receiver methodSignatureForSelector:action];
        if (!sig || sig.numberOfArguments!=count+2) return 0;
        const char *ret=sig.methodReturnType;
        while (*ret && strchr("rnNoORV", *ret)) ++ret;
        if (object ? (*ret!='@' && *ret!='#') : (*ret=='@' || *ret=='#')) return 0;
        if (*ret!='v' && (capacity<sig.methodReturnLength || !output)) return 0;
        NSInvocation *inv=[NSInvocation invocationWithMethodSignature:sig];
        inv.target=receiver;
        inv.selector=action;
        NSMutableArray *keepers=[NSMutableArray array];
        for (NSUInteger i=0;i<count;++i) {
            NSUInteger index=i+2;
            const char *tag=[sig getArgumentTypeAtIndex:index];
            while (*tag && strchr("rnNoORV",*tag)) ++tag;
            STInvocationArgument arg=args[i];
            if (*tag=='@' || *tag=='#') {
                id value;
                if (arg.kind==1) value=(__bridge id)arg.value;
                else if (arg.kind==2) value=[[NSString alloc] initWithBytes:arg.value length:arg.count encoding:NSUTF8StringEncoding];
                else return 0;
                if (value) [keepers addObject:value];
                [inv setArgument:&value atIndex:index];
            } else {
                NSUInteger n=0;
                NSGetSizeAndAlignment(tag,&n,NULL);
                if (arg.kind!=0 || !arg.value || arg.count!=n) return 0;
                [inv setArgument:(void *)arg.value atIndex:index];
            }
        }
        [inv invoke];
        if (object) {
            __unsafe_unretained id result=nil;
            [inv getReturnValue:&result];
            *(void **)output=(__bridge_retained void *)result;
        } else if (*ret!='v') [inv getReturnValue:output];
        (void)[keepers count];
        return 1;
    }
}