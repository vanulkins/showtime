// Source-level Swift preprocessing. Read data only, never evaluate a package manifest.
import Foundation
import SwiftSyntax
import SwiftParser

struct Change:Encodable {
    let start:Int
    let end:Int
    let text:String
}
struct Declaration:Encodable {
    let names:[String]
    let kind:String
    let start:Int
    let end:Int
    let references:[String]
    let lookups:[String]
    let fields:[String]
    let conformance:Bool
    let privateToFile:Bool
}
struct ImportSite:Encodable {
    let name:String
    let start:Int
    let end:Int
    let exported:Bool
}
struct FileInfo:Encodable {
    var changes=[Change]()
    var declarations=[Declaration]()
    var modules=[String]()
    var importSites=[ImportSite]()
    var resources=[String]()
    var issues=[String]()
}

private func identifiers(_ node:some SyntaxProtocol) -> [String] {
    var names=Set<String>()
    for token in node.tokens(viewMode:.sourceAccurate) {
        if case .identifier(let name)=token.tokenKind { names.insert(name) }
    }
    return names.sorted()
}

// Distinguish references that need declarations from argument labels,
// string contents and member names such as "\u{2e}title".
private final class References:SyntaxVisitor {
    var names=Set<String>()
    var members=Set<String>()
    var locals=Set<String>()
    override func visit(_ node:DeclReferenceExprSyntax) -> SyntaxVisitorContinueKind {
        let name=node.baseName.text
        if let m=node.parent?.as(MemberAccessExprSyntax.self),m.declName.id==node.id {
            members.insert(name)
        } else { names.insert(name) }
        return .visitChildren
    }
    override func visit(_ node:IdentifierTypeSyntax) -> SyntaxVisitorContinueKind {
        names.insert(node.name.text)
        return .visitChildren
    }
    override func visit(_ node:MemberTypeSyntax) -> SyntaxVisitorContinueKind {
        members.insert(node.name.text)
        return .visitChildren
    }
    override func visit(_ node:IdentifierPatternSyntax) -> SyntaxVisitorContinueKind {
        locals.insert(node.identifier.text)
        return .visitChildren
    }
    override func visit(_ node:FunctionParameterSyntax) -> SyntaxVisitorContinueKind {
        locals.insert((node.secondName ?? node.firstName).text)
        return .visitChildren
    }
}
private final class SourceVisitor:SyntaxVisitor {
    var info=FileInfo()
    let indexing:Bool
    init(indexing:Bool) {
        self.indexing=indexing
        super.init(viewMode:.sourceAccurate)
    }
    func edit(_ node:some SyntaxProtocol,_ value:String) {
        info.changes.append(Change(start:node.positionAfterSkippingLeadingTrivia.utf8Offset,
                                   end:node.endPositionBeforeTrailingTrivia.utf8Offset,text:value))
    }
    override func visit(_ node:ImportDeclSyntax) -> SyntaxVisitorContinueKind {
        let path=node.path.trimmedDescription
        if let module=node.path.first { info.modules.append(module.name.text) }
        switch path {
        case "Darwin": edit(node.path,"Glibc")
        case "UIKit.UIGestureRecognizerSubclass": edit(node.path,"UIKit")
        case "ObjectiveC.runtime","ObjectiveC.message": edit(node.path,"ObjectiveC")
        default: break
        }
        return .skipChildren
    }
    override func visit(_ node:AttributeSyntax) -> SyntaxVisitorContinueKind {
        switch node.attributeName.trimmedDescription {
        case "objc","objcMembers","nonobjc","IBAction","IBOutlet","IBInspectable","IBDesignable","NSCopying":
            edit(node,"")
        default: return .visitChildren
        }
        return .skipChildren
    }
    override func visit(_ node:MacroExpansionExprSyntax) -> SyntaxVisitorContinueKind {
        guard node.macroName.text=="selector", node.arguments.count==1,
              let argument=node.arguments.first, argument.label == nil else { return .visitChildren }
        let expression=argument.expression
        var method:DeclReferenceExprSyntax
        var target="Self"
        if let qualified=expression.as(MemberAccessExprSyntax.self) {
            method=qualified.declName
            if let base=qualified.base, base.trimmedDescription != "self" { target=base.trimmedDescription }
        } else if let bare=expression.as(DeclReferenceExprSyntax.self) { method=bare }
        else { info.issues.append(node.trimmedDescription); return .skipChildren }
        let name=method.baseName.text
        let arity=method.argumentNames?.arguments.count ?? 0
        if arity>2 {
            info.issues.append(node.trimmedDescription)
            return .skipChildren
        }
        // Keep the unbound reference so normal overload checks and overrides still apply.
        let ref=target+"."+method.trimmedDescription
        let label=String(reflecting:name)
        edit(node,"Selector("+label+", "+ref+")")
        return .skipChildren
    }
    override func visit(_ node:IdentifierTypeSyntax) -> SyntaxVisitorContinueKind {
        let old=node.name.text
        let mappings=["CFString":"String","CFArray":"NSArray","CFData":"Data",
                      "CFDictionary":"NSDictionary","CFAttributedString":"NSAttributedString"]
        if let mapped=mappings[old] {
            let prev=node.name.previousToken(viewMode:.sourceAccurate)?.text
            if prev=="as" || old=="CFString" { edit(node.name,mapped) }
        }
        return .visitChildren
    }
    override func visit(_ node:SequenceExprSyntax) -> SyntaxVisitorContinueKind {
        let expressions=Array(node.elements)
        if expressions.count==3,
           let call=expressions.first?.as(FunctionCallExprSyntax.self),
           call.calledExpression.trimmedDescription=="NSClassFromString",
           expressions[1].trimmedDescription=="as!",expressions[2].trimmedDescription=="NSObject.Type" {
            edit(node,"STObjectiveClass("+call.arguments.trimmedDescription+")!")
            return .skipChildren
        }
        return .visitChildren
    }
    override func visit(_ node:FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
        if node.calledExpression.trimmedDescription=="unsafeBitCast",node.arguments.count==2,
           let first=node.arguments.first,let last=node.arguments.last,
           last.expression.trimmedDescription.filter({!$0.isWhitespace})=="(@convention(c)(Any?,Selector,Any?)->NSObject).self" {
            // Do not cast an Objective-C IMP to the Swift calling convention.
            edit(node,"stObjectFactory("+first.expression.trimmedDescription+")")
            return .skipChildren
        }
        if let member=node.calledExpression.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text=="isEqual",let base=member.base,
           let tuple=base.as(TupleExprSyntax.self),tuple.elements.count==1,
           let exp=tuple.elements.first?.expression.as(SequenceExprSyntax.self),
           exp.elements.last?.trimmedDescription=="AnyObject",node.arguments.count==1,
           let arg=node.arguments.first {
            edit(node,"stObjectEqual("+base.trimmedDescription+", "+arg.expression.trimmedDescription+")")
            return .skipChildren
        }
        if node.calledExpression.trimmedDescription=="CFGetTypeID",
           let comparison=node.parent?.as(ExprListSyntax.self),
           comparison.contains(where:{ ["CGColor.typeID","CGPath.typeID","CGImage.typeID"].contains($0.trimmedDescription) }) {
            edit(node.calledExpression,"STGraphicsTypeID")
        }
        // Linux protocols use default implementations for optional delegate methods.
        if let optional=node.calledExpression.as(OptionalChainingExprSyntax.self),
           let member=optional.expression.as(MemberAccessExprSyntax.self) {
            let name=member.declName.baseName.text
            let delegates=["scrollViewDidScroll","scrollViewDidZoom","scrollViewWillBeginDragging",
                "scrollViewWillEndDragging","scrollViewDidEndDragging","scrollViewWillBeginDecelerating",
                "scrollViewDidEndDecelerating","scrollViewDidEndScrollingAnimation","viewForZooming",
                "scrollViewWillBeginZooming","scrollViewDidEndZooming","scrollViewShouldScroll",
                "scrollViewShouldScrollToTop","scrollViewDidScrollToTop","scrollViewDidChangeAdjustedContentInset",
                "accessibilityScrollStatus","accessibilityAttributedScrollStatus","gestureRecognizerShouldBegin",
                "gestureRecognizer"]
            if delegates.contains(name) { edit(optional.questionMark,"") }
        }
        if let member=node.calledExpression.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text=="enumerateSubstrings",
           node.arguments.count==2, let first=node.arguments.first, first.label?.text=="in",
           let last=node.arguments.last, last.label?.text=="options", last.expression.trimmedDescription==".byWords" {
            edit(member.declName,"stEnumerateWords")
            edit(node.arguments,"in: "+first.expression.trimmedDescription)
        }
        if let first=node.arguments.first,
           let literal=first.expression.as(StringLiteralExprSyntax.self),
           literal.segments.count==1, let plain=literal.segments.first?.as(StringSegmentSyntax.self),
           ["UIImage","Image","NSImage","UIColor","Color"].contains(node.calledExpression.trimmedDescription) {
            info.resources.append(plain.content.text)
        }
        return .visitChildren
    }
    func declarations(_ statements:CodeBlockItemListSyntax) {
        for statement in statements {
            let value=statement.item
            if let clause=value.as(ImportDeclSyntax.self),let path=clause.path.first {
                info.importSites.append(ImportSite(name:path.name.text,
                    start:statement.position.utf8Offset,end:statement.endPosition.utf8Offset,
                    exported:clause.attributes.trimmedDescription.contains("@_exported")))
                continue
            }
            var isConformance=false
            var names=[String]()
            if let x=value.as(ClassDeclSyntax.self) { names=[x.name.text] }
            else if let x=value.as(StructDeclSyntax.self) { names=[x.name.text] }
            else if let x=value.as(EnumDeclSyntax.self) { names=[x.name.text] }
            else if let x=value.as(ProtocolDeclSyntax.self) { names=[x.name.text] }
            else if let x=value.as(ActorDeclSyntax.self) { names=[x.name.text] }
            else if let x=value.as(FunctionDeclSyntax.self) { names=[x.name.text] }
            else if let x=value.as(TypeAliasDeclSyntax.self) { names=[x.name.text] }
            else if let x=value.as(VariableDeclSyntax.self) { names=x.bindings.map { $0.pattern.trimmedDescription } }
            else if let x=value.as(ExtensionDeclSyntax.self) {
                names=[x.extendedType.trimmedDescription]
                isConformance=x.inheritanceClause != nil
                for member in x.memberBlock.members {
                    if member.decl.is(InitializerDeclSyntax.self) { names.append("init") }
                    if member.decl.is(SubscriptDeclSyntax.self) { names.append("subscript") }
                    if let type=member.decl.as(StructDeclSyntax.self) { names.append(type.name.text) }
                    if let type=member.decl.as(ClassDeclSyntax.self) { names.append(type.name.text) }
                    if let type=member.decl.as(EnumDeclSyntax.self) { names.append(type.name.text) }
                    if let type=member.decl.as(TypeAliasDeclSyntax.self) { names.append(type.name.text) }
                    if let f=member.decl.as(FunctionDeclSyntax.self) { names.append(f.name.text) }
                    if let v=member.decl.as(VariableDeclSyntax.self) { names += v.bindings.map { $0.pattern.trimmedDescription } }
                }
            }
            let refs=References(viewMode:.sourceAccurate)
            refs.walk(statement)
            var access=false
            if let decl=value.asProtocol(WithModifiersSyntax.self) {
                access=decl.modifiers.contains { ["private","fileprivate"].contains($0.name.text) && $0.detail == nil }
            }
            info.declarations.append(Declaration(names:names,kind:"\(value.kind)",
                start:statement.position.utf8Offset,end:statement.endPosition.utf8Offset,references:identifiers(statement),
                lookups:refs.names.subtracting(refs.locals).sorted(),fields:refs.members.sorted(),
                conformance:isConformance,privateToFile:access))
        }
    }
}

let isIndex=CommandLine.arguments.contains("--index")
let encoder=JSONEncoder()
encoder.outputFormatting=[.sortedKeys,.withoutEscapingSlashes]
while let line=readLine() {
    let source=try JSONDecoder().decode(String.self,from:Data(line.utf8))
    let parsed=Parser.parse(source:source)
    if CommandLine.arguments.count == 5 && CommandLine.arguments[1] == "--input" {
        let data = inputProjection(parsed, CommandLine.arguments)
        print(String(decoding: try encoder.encode(data), as: UTF8.self))
        continue
    }
    let visitor=SourceVisitor(indexing:isIndex)
    if isIndex { visitor.declarations(parsed.statements) }
    visitor.walk(parsed)
    var info=visitor.info
    if parsed.hasError { info.issues.append("Swift parser reports a syntax error") }
    print(String(decoding:try encoder.encode(info),as:UTF8.self))
}
