#pragma once
#import <UIKit/UIKit.h>
typedef UIView *(^ASDisplayNodeViewBlock)(void);
@interface ASDisplayNode : NSObject
@property(nonatomic,readonly) UIView *view;
@property(nonatomic,readonly) CALayer *layer;
@property(nonatomic,readonly,getter=isNodeLoaded) BOOL nodeLoaded;
@property(nonatomic,weak,readonly) ASDisplayNode *supernode;
@property(nonatomic,readonly) NSArray<ASDisplayNode *> *subnodes;
@property(nonatomic) CGRect frame, bounds;
@property(nonatomic) CGPoint position;
@property(nonatomic,strong) UIColor *backgroundColor;
@property(nonatomic) CGFloat alpha, cornerRadius;
@property(nonatomic,getter=isHidden) BOOL hidden;
@property(nonatomic) BOOL clipsToBounds, userInteractionEnabled;
- (instancetype)initWithViewBlock:(ASDisplayNodeViewBlock)block;
- (void)addSubnode:(ASDisplayNode *)node;
- (void)removeFromSupernode;
- (void)didLoad;
- (void)layout;
- (void)layoutIfNeeded;
- (void)setNeedsLayout;
@end
