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
    let initializers:[[String]]
    let conformance:Bool
    let conformances:[String]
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
    var baseTypes=[String:String]()
    var declarativeViews=[String]()
    var connectedTypes=[String]()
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
    var outerNames=Set<String>()
    override func visit(_ node:FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
        let called=node.calledExpression
        var typeName:String?
        if let decl=called.as(DeclReferenceExprSyntax.self),decl.baseName.text.first?.isUppercase == true {
            typeName=decl.baseName.text
        } else if let member=called.as(MemberAccessExprSyntax.self) {
            if member.declName.baseName.text=="init" {
                typeName=member.base?.as(DeclReferenceExprSyntax.self)?.baseName.text ?? "*"
            } else if member.declName.baseName.text.first?.isUppercase == true {
                typeName=member.declName.baseName.text
            }
        } else if let generic=called.as(GenericSpecializationExprSyntax.self) {
            typeName=generic.expression.as(DeclReferenceExprSyntax.self)?.baseName.text
        }
        if let typeName {
            var labels=node.arguments.map { $0.label?.text ?? "_" }
            if node.trailingClosure != nil { labels.append("*") }
            members.insert("@init:"+typeName+":"+labels.joined(separator:","))
        }
        return .visitChildren
    }
    override func visit(_ node:OptionalBindingConditionSyntax) -> SyntaxVisitorContinueKind {
        // The shorthand "if let state" reads the enclosing binding, as
        // does "guard let state = state". It cannot hide its own input.
        if let key=node.pattern.as(IdentifierPatternSyntax.self)?.identifier.text,
           node.initializer == nil || node.initializer?.value.as(DeclReferenceExprSyntax.self)?.baseName.text == key {
            outerNames.insert(key)
        }
        return .visitChildren
    }
    override func visit(_ node:PatternBindingSyntax) -> SyntaxVisitorContinueKind {
        if let key=node.pattern.as(IdentifierPatternSyntax.self)?.identifier.text,
           let value=node.initializer?.value, value.as(DeclReferenceExprSyntax.self)?.baseName.text == key {
            outerNames.insert(key)
        }
        return .visitChildren
    }
    override func visit(_ node:DeclReferenceExprSyntax) -> SyntaxVisitorContinueKind {
        let name=node.baseName.text
        if let m=node.parent?.as(MemberAccessExprSyntax.self),m.declName.id==node.id {
            members.insert(name)
        } else {
            names.insert(name)
            if name.first?.isUppercase == true {
                if let scope=node.parent?.as(MemberAccessExprSyntax.self), scope.base?.id==node.id,
                   scope.declName.baseName.text.first?.isUppercase == true {
                    members.insert("@scope:"+name+":"+scope.declName.baseName.text)
                } else { members.insert("@value:"+name) }
            }
        }
        return .visitChildren
    }
    override func visit(_ node:IdentifierTypeSyntax) -> SyntaxVisitorContinueKind {
        let name=node.name.text
        names.insert(name)
        if let scope=node.parent?.as(MemberTypeSyntax.self),scope.baseType.id==node.id {
            members.insert("@scope:"+name+":"+scope.name.text)
        } else { members.insert("@value:"+name) }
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
    var invocationTypes = [String:String]()
    let indexing:Bool
    override func visit(_ node:AttributedTypeSyntax) -> SyntaxVisitorContinueKind {
        guard let fn=node.baseType.as(FunctionTypeSyntax.self) else { return .visitChildren }
        let params=fn.parameters.map { $0.type.trimmedDescription }
        let result=fn.returnClause.type.trimmedDescription
        guard params.count>=2, params[1]=="Selector", ["AnyObject","NSObject"].contains(params[0]) else { return .visitChildren }
        for item in node.attributes where item.trimmedDescription.filter({!$0.isWhitespace})=="@convention(c)" {
            let signature="("+params.joined(separator:", ")+") -> "+result
            let values=params.indices.map { "p"+String($0) }
            let actual=values.dropFirst(2).map { "STNativeArgument(\($0))" }.joined(separator:", ")
            let type="("+signature+").self"
            invocationTypes[signature]="""
                if type == \(type) {
                    let thunk:\(signature) = { \(values.joined(separator:", ")) in
                        method.call(p0,p1,[\(actual)],as:(\(result)).self)
                    }
                    return thunk as! T
                }
            """
            edit(item,"")
        }
        return .visitChildren
    }
    func appendThunks(at offset:Int) {
        if invocationTypes.isEmpty { return }
        let body=invocationTypes.keys.sorted().compactMap { invocationTypes[$0] }.joined(separator:"\n")
        let code="""

        #if ST_OBJC
        private func unsafeBitCast<T>(_ method:STNativeMethod,to type:T.Type) -> T {
        \(body)
            preconditionFailure("Unsupported Objective-C method type")
        }
        #endif

        """
        info.changes.append(Change(start:offset,end:offset,text:code))
    }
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
        if node.macroName.text == "imageLiteral", let argument = node.arguments.first,
           argument.label?.text == "resourceName",
           let value = argument.expression.as(StringLiteralExprSyntax.self),
           value.segments.count == 1, let raw = value.segments.first?.as(StringSegmentSyntax.self) {
            info.resources.append(raw.content.text)
            edit(node, "UIImage(named: " + value.trimmedDescription + ")!")
            return .skipChildren
        }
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
        if expressions.count==5,let call=expressions.first?.as(FunctionCallExprSyntax.self),
           call.calledExpression.trimmedDescription=="NSClassFromString",
           expressions[1].trimmedDescription=="as",expressions[2].trimmedDescription=="AnyObject",
           expressions[3].trimmedDescription=="as?",expressions[4].trimmedDescription=="NSObject" {
            edit(node,"stClassReference("+call.arguments.trimmedDescription+")")
            return .skipChildren
        }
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
            var conformances=[String]()
            var initializers=[[String]]()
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
                if let clause=x.inheritanceClause {
                    conformances=Array(Set(clause.inheritedTypes.flatMap { identifiers($0.type) })).sorted()
                }
                for member in x.memberBlock.members {
                    if let initializer=member.decl.as(InitializerDeclSyntax.self) {
                        names.append("init")
                        initializers.append(initializer.signature.parameterClause.parameters.map {
                            $0.firstName.text+($0.defaultValue == nil ? "" : "?")
                        })
                    }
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
                lookups:refs.names.subtracting(refs.locals).union(refs.outerNames).sorted(),fields:refs.members.sorted(),
                initializers:initializers,conformance:isConformance,conformances:conformances,privateToFile:access))
        }
    }
}

// Retry only a local binding on a line rejected by Swift's constraint solver.
// Preserve the original expression and the order of its evaluations.
private final class LocalChains: SyntaxVisitor {
    var edits = [Change]()
    let locations: SourceLocationConverter
    let lines: Set<Int>
    init(_ file: SourceFileSyntax, lines: Set<Int>) {
        self.locations = SourceLocationConverter(fileName:"source",tree:file)
        self.lines = lines
        super.init(viewMode:.sourceAccurate)
    }
    override func visit(_ node: FunctionCallExprSyntax) -> SyntaxVisitorContinueKind {
        // Negative lines are main actor diagnostics. Preserve actor enforcement at runtime.
        guard let member=node.calledExpression.as(MemberAccessExprSyntax.self),
              let receiver=member.base?.as(DeclReferenceExprSyntax.self),
              receiver.baseName.text.first?.isUppercase == true,
              node.arguments.isEmpty, node.trailingClosure == nil,
              lines.contains(-locations.location(for:member.declName.positionAfterSkippingLeadingTrivia).line),
              let binding=node.parent?.as(InitializerClauseSyntax.self),
              binding.value.id == node.id else { return .visitChildren }
        edits.append(Change(start:node.positionAfterSkippingLeadingTrivia.utf8Offset,
            end:node.endPositionBeforeTrailingTrivia.utf8Offset,
            text:"MainActor.assumeIsolated { "+node.trimmedDescription+" }"))
        return .skipChildren
    }
    override func visit(_ node: VariableDeclSyntax) -> SyntaxVisitorContinueKind {
        let start = node.positionAfterSkippingLeadingTrivia
        guard lines.contains(locations.location(for:start).line),
              node.parent?.parent?.parent?.is(CodeBlockSyntax.self) == true,
              node.bindings.count == 1, node.attributes.isEmpty, node.modifiers.isEmpty,
              let binding=node.bindings.first, binding.typeAnnotation == nil,
              let outer=binding.initializer?.value.as(FunctionCallExprSyntax.self),
              let access=outer.calledExpression.as(MemberAccessExprSyntax.self),
              let base=access.base?.as(FunctionCallExprSyntax.self),
              let inner=base.calledExpression.as(MemberAccessExprSyntax.self),
              inner.base?.is(DeclReferenceExprSyntax.self) == true,
              base.trailingClosure != nil else { return .visitChildren }
        let name="__stIntermediate_1_"+String(start.utf8Offset)
        edits.append(Change(start:start.utf8Offset,end:start.utf8Offset,text:"let "+name+" = "+base.trimmedDescription+"; "))
        edits.append(Change(start:base.positionAfterSkippingLeadingTrivia.utf8Offset,
            end:base.endPositionBeforeTrailingTrivia.utf8Offset,text:name))
        return .skipChildren
    }
}
let isIndex=CommandLine.arguments.contains("--index")
let encoder=JSONEncoder()
encoder.outputFormatting=[.sortedKeys,.withoutEscapingSlashes]
while let line=readLine() {
    let source=try JSONDecoder().decode(String.self,from:Data(line.utf8))
    let parsed=Parser.parse(source:source)
    if CommandLine.arguments.count == 4 && CommandLine.arguments[1] == "--namespace" {
        let names=Set(CommandLine.arguments[3].split(separator:",").map(String.init))
        let data=namespaceProjection(parsed,CommandLine.arguments[2],names)
        print(String(decoding: try encoder.encode(data), as: UTF8.self))
        continue
    }
    if CommandLine.arguments.count == 5 && CommandLine.arguments[1] == "--input" {
        let data = inputProjection(parsed, CommandLine.arguments)
        print(String(decoding: try encoder.encode(data), as: UTF8.self))
        continue
    }
    if CommandLine.arguments.count == 3 && CommandLine.arguments[1] == "--split" {
        let lines = Set(CommandLine.arguments[2].split(separator:",").compactMap { Int($0) })
        let split = LocalChains(parsed,lines:lines)
        split.walk(parsed)
        print(String(decoding:try encoder.encode(split.edits),as:UTF8.self))
        continue
    }
    let visitor=SourceVisitor(indexing:isIndex)
    if isIndex { visitor.declarations(parsed.statements) }
    visitor.walk(parsed)
    visitor.appendThunks(at:source.utf8.count)
    var info=visitor.info
    for statement in parsed.statements {
        if let decl=statement.item.as(StructDeclSyntax.self),
           decl.inheritanceClause?.inheritedTypes.contains(where:{ ["View","SwiftUI.View"].contains($0.type.trimmedDescription) }) == true {
            info.declarativeViews.append(decl.name.text)
        }
        guard let cls = statement.item.as(ClassDeclSyntax.self),
              let first = cls.inheritanceClause?.inheritedTypes.first else { continue }
        info.baseTypes[cls.name.text] = first.type.trimmedDescription
        if cls.memberBlock.members.contains(where: {
            $0.decl.as(VariableDeclSyntax.self)?.attributes.contains(where: {
                $0.as(AttributeSyntax.self)?.attributeName.trimmedDescription == "IBOutlet"
            }) == true
        }) { info.connectedTypes.append(cls.name.text) }
    }
    if parsed.hasError { info.issues.append("Swift parser reports a syntax error") }
    print(String(decoding:try encoder.encode(info),as:UTF8.self))
}
