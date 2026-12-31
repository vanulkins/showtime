import Foundation
import CoreText

// The offsets accepted by the layout API are glyph indices, while selections
// and NSAttributedString use UTF-16. Keep both ranges for each shaped line.
private struct TextFragment {
    let line:CTLine
    let range:NSRange
    let glyphs:NSRange
    let rect:CGRect
    let ascent:CGFloat
}

open class NSTextContainer:NSObject {
    open var size:CGSize
    open var lineFragmentPadding:CGFloat=5
    open var maximumNumberOfLines:Int=0
    open var lineBreakMode:NSLineBreakMode = .byWordWrapping
    public init(size:CGSize = .zero) { self.size=size }
}
open class NSLayoutManager:NSObject {
    private var fragments:[TextFragment]=[]
    private var storage:NSAttributedString=NSAttributedString(string:"")
    private var containers:[NSTextContainer]=[]
    private var width:CGFloat=0
    fileprivate weak var view:UITextView?

    public func addTextContainer(_ container:NSTextContainer) { containers.append(container) }
    public var textContainers:[NSTextContainer] { containers }
    fileprivate func shape(_ string:NSAttributedString,_ limit:CGFloat,_ align:NSTextAlignment,_ maximum:Int) {
        fragments.removeAll(keepingCapacity:true)
        storage=string
        width=max(1,min(100000,limit))
        let typesetter=CTTypesetterCreateWithAttributedString(string)
        let text=string.string as NSString
        var position=0,glyph=0,y:CGFloat=0
        while position < string.length && (maximum == 0 || fragments.count < maximum) {
            var count=CTTypesetterSuggestLineBreak(typesetter,position,Double(width))
            if count == 0 { count=text.rangeOfComposedCharacterSequence(at:position).length }
            var end=position+count
            while end>position && [10,13].contains(text.character(at:end-1)) { end -= 1 }
            if end == position+count && end < string.length && [10,13].contains(text.character(at:end)) {
                count += 1
                if end+1 < string.length && text.character(at:end)==13 && text.character(at:end+1)==10 { count += 1 }
            }
            let line=CTTypesetterCreateLine(typesetter,CFRangeMake(position,end-position))
            var ascent:CGFloat=0,descent:CGFloat=0,leading:CGFloat=0
            let length=CGFloat(CTLineGetTypographicBounds(line,&ascent,&descent,&leading))
            if ascent+descent==0 {
                let font=string.attribute(.font,at:position,effectiveRange:nil) as? UIFont ?? UIFont.systemFont(ofSize:12)
                ascent=font.ascender
                descent = -font.descender
            }
            let x:CGFloat=align == .center ? (width-length)*0.5 : align == .right ? width-length:0
            let rect=CGRect(x:x,y:y,width:length,height:ceil(ascent+descent+leading))
            let glyphs=max(1,CTLineGetGlyphCount(line)+position+count-end)
            fragments.append(TextFragment(line:line,range:NSRange(location:position,length:count),glyphs:NSRange(location:glyph,length:glyphs),rect:rect,ascent:ascent))
            y=rect.maxY
            glyph += glyphs
            position += count
        }
    }
    private func prepare() { view?.layoutTextIfNeeded() }
    open var numberOfGlyphs:Int { prepare(); return fragments.last.map { NSMaxRange($0.glyphs) } ?? 0 }
    @discardableResult public func lineFragmentRect(forGlyphAt index:Int,effectiveRange range:NSRangePointer?) -> CGRect {
        prepare()
        guard let fragment=fragments.first(where:{ NSLocationInRange(index,$0.glyphs) }) else {
            range?.pointee=NSRange(location:index,length:0)
            return .zero
        }
        range?.pointee=fragment.glyphs
        return CGRect(x:0,y:fragment.rect.minY,width:width,height:fragment.rect.height)
    }
    public func usedRect(for container:NSTextContainer) -> CGRect {
        prepare()
        return fragments.reduce(CGRect.zero) { $0.union($1.rect) }
    }
    public func glyphRange(for container:NSTextContainer) -> NSRange { NSRange(location:0,length:numberOfGlyphs) }
    public func drawGlyphs(forGlyphRange glyphRange:NSRange,at point:CGPoint) {
        prepare()
        guard let context=UIGraphicsGetCurrentContext() else { return }
        let matrix=context.textMatrix,position=context.textPosition
        defer { context.textMatrix=matrix; context.textPosition=position }
        context.textMatrix=CGAffineTransform(scaleX:1,y:-1)
        for f in fragments where NSIntersectionRange(f.glyphs,glyphRange).length>0 {
            context.textPosition=CGPoint(x:point.x+f.rect.minX,y:point.y+f.rect.minY+f.ascent)
            CTLineDraw(f.line,context)
        }
    }
}

open class UITextView:UIScrollView {
    public let textContainer:NSTextContainer
    public let layoutManager=NSLayoutManager()
    open var textContainerInset=UIEdgeInsets(top:8,left:0,bottom:8,right:0) { didSet { invalidate() } }
    open var textAlignment:NSTextAlignment = .natural { didSet { invalidate() } }
    open var isEditable=true
    open var isSelectable=true
    open var keyboardAppearance:UIKeyboardAppearance = .default
    open var keyboardType:UIKeyboardType = .default
    open var returnKeyType:UIReturnKeyType = .default
    open var font:UIFont?=UIFont.systemFont(ofSize:12) { didSet { if text != nil { text=text } } }
    open var textColor:UIColor? = .black { didSet { if text != nil { text=text } } }
    open var selectedRange:NSRange=NSRange(location:0,length:0)
    open var typingAttributes:[NSAttributedString.Key:Any]=[:]
    open var attributedText:NSAttributedString! = NSAttributedString(string:"") {
        didSet {
            selectedRange=NSRange(location:attributedText?.length ?? 0,length:0)
            invalidate()
        }
    }
    open var text:String! {
        get { attributedText?.string }
        set { attributedText=NSAttributedString(string:newValue ?? "",attributes:attributes) }
    }
    private var attributes:[NSAttributedString.Key:Any] {
        var attrs=typingAttributes
        attrs[.font]=attrs[.font] ?? font
        attrs[.foregroundColor]=attrs[.foregroundColor] ?? textColor
        return attrs
    }
    private var renderedWidth:CGFloat?
    private var offset:CGPoint { CGPoint(x:textContainerInset.left+textContainer.lineFragmentPadding,y:textContainerInset.top) }
    private var padding:CGFloat { textContainerInset.left+textContainerInset.right+textContainer.lineFragmentPadding*2 }
    private func invalidate() { renderedWidth=nil; setNeedsLayout(); setNeedsDisplay() }
    fileprivate func layoutTextIfNeeded() {
        let w=bounds.width-padding
        if renderedWidth == w { return }
        renderedWidth=w
        layoutManager.shape(attributedText ?? NSAttributedString(string:""),w,textAlignment,textContainer.maximumNumberOfLines)
    }
    public override init(frame:CGRect = .zero) {
        textContainer=NSTextContainer(size:frame.size)
        super.init(frame:frame)
        layoutManager.view=self
        layoutManager.addTextContainer(textContainer)
    }
    public required init?(coder:NSCoder){ return nil }
    open override var canBecomeFirstResponder:Bool { isEditable || isSelectable }
    open func insertText(_ value:String) {
        guard isEditable else { return }
        let text=NSMutableAttributedString(attributedString:attributedText ?? NSAttributedString(string:""))
        let range=NSIntersectionRange(selectedRange,NSRange(location:0,length:text.length))
        let start=min(selectedRange.location,text.length)
        text.replaceCharacters(in:NSRange(location:start,length:range.length),with:NSAttributedString(string:value,attributes:attributes))
        attributedText=text
        selectedRange=NSRange(location:start+value.utf16.count,length:0)
        NotificationCenter.default.post(name:Self.textDidChangeNotification,object:self)
    }
    open func deleteBackward() {
        if selectedRange.length==0 && selectedRange.location>0 {
            selectedRange=(text as NSString).rangeOfComposedCharacterSequence(at:selectedRange.location-1)
        }
        insertText("")
    }
    public static let textDidChangeNotification=NSNotification.Name("UITextViewTextDidChangeNotification")
    open override func layoutSubviews() {
        super.layoutSubviews()
        layoutTextIfNeeded()
        let rect=layoutManager.usedRect(for:textContainer)
        contentSize=CGSize(width:bounds.width,height:rect.height+textContainerInset.top+textContainerInset.bottom)
    }
    open override func sizeThatFits(_ size:CGSize) -> CGSize {
        let manager=NSLayoutManager()
        manager.shape(attributedText ?? NSAttributedString(string:""),size.width-padding,textAlignment,textContainer.maximumNumberOfLines)
        let rect=manager.usedRect(for:textContainer)
        return CGSize(width:size.width,height:ceil(rect.height+textContainerInset.top+textContainerInset.bottom))
    }
    open override func draw(_ rect:CGRect) {
        layoutManager.drawGlyphs(forGlyphRange:layoutManager.glyphRange(for:textContainer),
                                 at:CGPoint(x:offset.x-bounds.minX,y:offset.y-bounds.minY))
    }
}

// Lightweight script detection for direction hints. This is not a full language classifier.
public struct NSLinguisticTagScheme:RawRepresentable {
    public let rawValue:String
    public init(rawValue:String) { self.rawValue=rawValue }
    public static let language=Self(rawValue:"Language")
}
public struct NSLinguisticTag:RawRepresentable {
    public let rawValue:String
    public init(rawValue:String) { self.rawValue=rawValue }
}
public class NSLinguisticTagger {
    public var string:String?
    public init(tagSchemes:[NSLinguisticTagScheme],options:UInt) {}
    public func tag(at index:Int,scheme:NSLinguisticTagScheme,tokenRange:NSRangePointer?,sentenceRange:NSRangePointer?) -> NSLinguisticTag? {
        guard let text=string as NSString?, index>=0,index<text.length,scheme.rawValue=="Language" else { return nil }
        let rest=NSRange(location:index,length:text.length-index)
        tokenRange?.pointee=rest
        sentenceRange?.pointee=rest
        for scalar in text.substring(from:index).unicodeScalars where CharacterSet.letters.contains(scalar) {
            switch scalar.value {
            case 0x590...0x5ff: return NSLinguisticTag(rawValue:"he")
            case 0x600...0x8ff,0xfb50...0xfdff,0xfe70...0xfeff: return NSLinguisticTag(rawValue:"ar")
            case 0x400...0x52f: return NSLinguisticTag(rawValue:"und-Cyrl")
            default:return NSLinguisticTag(rawValue:"und")
            }
        }
        return nil
    }
}

public extension CTFont {
    static var systemFontSize:CGFloat { 17 }
    static var smallSystemFontSize:CGFloat { 12 }
    static var labelFontSize:CGFloat { 17 }
    static var buttonFontSize:CGFloat { 18 }
}
public struct NSStringDrawingOptions:OptionSet {
    public let rawValue:Int
    public init(rawValue:Int) { self.rawValue=rawValue }
    public static let usesLineFragmentOrigin=Self(rawValue:1)
    public static let usesFontLeading=Self(rawValue:2)
    public static let usesDeviceMetrics=Self(rawValue:8)
    public static let truncatesLastVisibleLine=Self(rawValue:32)
}
public final class NSStringDrawingContext {
    public var minimumScaleFactor:CGFloat=0
    public private(set) var actualScaleFactor:CGFloat=1
    public init() {}
}
public extension NSAttributedString {
    func boundingRect(with size:CGSize,options:NSStringDrawingOptions=[],context:NSStringDrawingContext?) -> CGRect {
        if !options.contains(.usesLineFragmentOrigin) { return CGRect(origin:.zero,size:self.size()) }
        let manager=NSLayoutManager()
        manager.shape(self,size.width>0 ? size.width:100000,.left,0)
        var rect=manager.usedRect(for:NSTextContainer(size:size))
        if size.height>0 { rect.size.height=min(rect.height,size.height) }
        return rect
    }
    func draw(with rect:CGRect,options:NSStringDrawingOptions,context:NSStringDrawingContext?) {
        guard let ctx=UIGraphicsGetCurrentContext() else { return }
        ctx.saveGState()
        defer { ctx.restoreGState() }
        ctx.clip(to:rect)
        let manager=NSLayoutManager()
        manager.shape(self,rect.width,.left,options.contains(.usesLineFragmentOrigin) ? 0:1)
        manager.drawGlyphs(forGlyphRange:NSRange(location:0,length:manager.numberOfGlyphs),at:rect.origin)
    }
}
public extension NSString {
    func boundingRect(with size:CGSize,options:NSStringDrawingOptions=[],attributes:[NSAttributedString.Key:Any]?=nil,context:NSStringDrawingContext?) -> CGRect {
        NSAttributedString(string:self as String,attributes:attributes).boundingRect(with:size,options:options,context:context)
    }
    func size(withAttributes attrs:[NSAttributedString.Key:Any]?=nil) -> CGSize {
        NSAttributedString(string:self as String,attributes:attrs).size()
    }
}
