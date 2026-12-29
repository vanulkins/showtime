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
}
struct FileInfo:Encodable {
    var changes=[Change]()
    var declarations=[Declaration]()
    var modules=[String]()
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
    override func visit(_ node:FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
        if let member=node.calledExpression.as(MemberAccessExprSyntax.self),
           member.declName.baseName.text=="enumerateSubstrings",
           node.arguments.count==2, let first=node.arguments.first, first.label?.text=="in",
           let last=node.arguments.last, last.label?.text=="options", last.expression.trimmedDescription==".byWords" {
            edit(member.declName,"stEnumerateWords")
            edit(node.arguments,"in: "+first.expression.trimmedDescription)
        }
        if indexing,let first=node.arguments.first,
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
            if value.is(ImportDeclSyntax.self) { continue }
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
                for member in x.memberBlock.members {
                    if let f=member.decl.as(FunctionDeclSyntax.self) { names.append(f.name.text) }
                    if let v=member.decl.as(VariableDeclSyntax.self) { names += v.bindings.map { $0.pattern.trimmedDescription } }
                }
            }
            info.declarations.append(Declaration(names:names,kind:"\(value.kind)",
                start:statement.position.utf8Offset,end:statement.endPosition.utf8Offset,references:identifiers(statement)))
        }
    }
}

let isIndex=CommandLine.arguments.contains("--index")
let encoder=JSONEncoder()
encoder.outputFormatting=[.sortedKeys,.withoutEscapingSlashes]
while let line=readLine() {
    let source=try JSONDecoder().decode(String.self,from:Data(line.utf8))
    let parsed=Parser.parse(source:source)
    let visitor=SourceVisitor(indexing:isIndex)
    if isIndex { visitor.declarations(parsed.statements) }
    visitor.walk(parsed)
    var info=visitor.info
    if parsed.hasError { info.issues.append("Swift parser reports a syntax error") }
    print(String(decoding:try encoder.encode(info),as:UTF8.self))
}
