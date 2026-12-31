// Static projection of an explicitly selected, immutable constructor input.
// Return deletion ranges in the pinned source. No value or expression is synthesized.
import Foundation
import SwiftSyntax
import SwiftParser

private struct InputProjection: Encodable {
    let name: String
    let fields: [String]
    var removed = [[Int]]()
    var arguments: [String]?
    var error: String?
    mutating func remove(_ syntax: some SyntaxProtocol) {
        removed.append([syntax.position.utf8Offset, syntax.endPosition.utf8Offset])
    }
    mutating func keepParameters(_ parameters: FunctionParameterListSyntax, _ used: Set<String>) {
        let last = parameters.last { used.contains(($0.secondName ?? $0.firstName).text) }
        for item in parameters {
            if !used.contains((item.secondName ?? item.firstName).text) {
                remove(item)
            } else if item.id == last?.id, let comma = item.trailingComma {
                remove(comma)
            }
        }
    }
}

private func inputNames(_ syntax: some SyntaxProtocol) -> Set<String> {
    let refs = References(viewMode: .sourceAccurate)
    refs.walk(syntax)
    return refs.names
}

private final class Writes: SyntaxVisitor {
    var names = Set<String>()
    var exits = false
    override func visit(_ node: SequenceExprSyntax) -> SyntaxVisitorContinueKind {
        let expressions=Array(node.elements)
        if expressions.count>=3,
           expressions[1].is(AssignmentExprSyntax.self) ||
           ["+=","-=","*=","/=","|=","&="].contains(expressions[1].trimmedDescription) {
            names.formUnion(inputNames(expressions[0]))
        }
        return .visitChildren
    }
    override func visit(_ node: InOutExprSyntax) -> SyntaxVisitorContinueKind {
        names.formUnion(inputNames(node.expression))
        return .visitChildren
    }
    override func visit(_ node: ReturnStmtSyntax) -> SyntaxVisitorContinueKind {
        exits=true
        return .skipChildren
    }
}

private func projectRecord(_ block: MemberBlockSyntax, _ name: String,
                           _ requested: Set<String>) -> InputProjection {
    var names = Set<String>()
    for member in block.members {
        if let decl = member.decl.as(VariableDeclSyntax.self), decl.bindingSpecifier.text == "let",
           decl.bindings.count == 1, let binding = decl.bindings.first,
           binding.accessorBlock == nil, binding.initializer == nil,
           let field = binding.pattern.as(IdentifierPatternSyntax.self)?.identifier.text,
           requested.contains(field) {
            names.insert(field)
        }
    }
    var out = InputProjection(name: name, fields: names.sorted())
    var initializers = 0
    var assignments = Set<String>()
    for member in block.members {
        let decl = member.decl
        if let item = decl.as(VariableDeclSyntax.self),
           let key = item.bindings.first?.pattern.trimmedDescription, names.contains(key) { continue }
        if let function = decl.as(FunctionDeclSyntax.self),function.name.text == "==" { continue }
        if let initializer = decl.as(InitializerDeclSyntax.self), let body = initializer.body {
            let parameters = initializer.signature.parameterClause.parameters
            let labels = Set(parameters.map { $0.firstName.text })
            if !names.isSubset(of: labels) { out.remove(member); continue }
            initializers += 1
            // Walk backwards through local data flow. Retain the original
            // branch that computes a stored property, including any enum or
            // argument on which that branch depends.
            var reads=Set<String>()
            for item in body.statements.reversed() {
                if let seq=item.item.as(SequenceExprSyntax.self), seq.elements.count>=3,
                   let lhs=seq.elements.first?.as(MemberAccessExprSyntax.self),
                   lhs.base?.trimmedDescription=="self",
                   seq.elements.dropFirst().first?.is(AssignmentExprSyntax.self)==true {
                    let field=lhs.declName.baseName.text
                    if names.contains(field) {
                        assignments.insert(field)
                        for value in seq.elements.dropFirst(2) { reads.formUnion(inputNames(value)) }
                    } else { out.remove(item) }
                } else if let local=item.item.as(VariableDeclSyntax.self),local.bindings.count==1,
                    let binding=local.bindings.first,let key=binding.pattern.as(IdentifierPatternSyntax.self)?.identifier.text {
                    if reads.contains(key) {
                        reads.remove(key)
                        if let value=binding.initializer?.value { reads.formUnion(inputNames(value)) }
                    } else { out.remove(item) }
                } else {
                    let effects=Writes(viewMode:.sourceAccurate)
                    effects.walk(item)
                    if effects.exits || effects.names.contains("self") {
                        out.error="A projected initializer has non-local control flow"
                    } else if effects.names.isDisjoint(with:reads) {
                        out.remove(item)
                    } else {
                        reads.formUnion(inputNames(item))
                    }
                }
            }
            out.keepParameters(parameters,reads)
            out.arguments=parameters.filter { reads.contains(($0.secondName ?? $0.firstName).text) }.map { $0.firstName.text }

        } else {
            out.remove(member)
        }
    }
    if initializers != 1 || assignments != names || names.isEmpty {
        out.error = "Expected a unique direct initializer for immutable properties of \(name)"
    }
    return out
}

private func projectFactory(_ function: FunctionDeclSyntax, _ target: String,
                            _ wanted: Set<String>) -> InputProjection {
    var out = InputProjection(name: function.name.text, fields: wanted.sorted())
    guard let body = function.body, let last = body.statements.last,
          let ret = last.item.as(ReturnStmtSyntax.self),
          let call = ret.expression?.as(FunctionCallExprSyntax.self),
          call.calledExpression.trimmedDescription == target, call.trailingClosure == nil else {
        out.error = "Expected a final return of a direct \(target) construction"
        return out
    }
    var refs = Set<String>()
    let kept = call.arguments.filter { wanted.contains($0.label?.text ?? "") }
    if kept.count != wanted.count {
        out.error = "Missing requested arguments in \(target) construction"
        return out
    }
    for argument in call.arguments {
        if wanted.contains(argument.label?.text ?? "") {
            refs.formUnion(inputNames(argument.expression))
            if argument.id == kept.last?.id, let comma = argument.trailingComma { out.remove(comma) }
        } else { out.remove(argument) }
    }
    var local = Set(function.signature.parameterClause.parameters.map { ($0.secondName ?? $0.firstName).text })
    for statement in body.statements {
        if let decl = statement.item.as(VariableDeclSyntax.self) {
            for binding in decl.bindings { local.insert(binding.pattern.trimmedDescription) }
        }
    }
    // Keep the entire branch, including its condition and both original
    // assignments. Swift still checks definite initialization and mutability.
    var assigned = Set<String>()
    for statement in body.statements.dropLast().reversed() {
        if let variable = statement.item.as(VariableDeclSyntax.self), variable.bindings.count == 1,
           let binding = variable.bindings.first,
           let key = binding.pattern.as(IdentifierPatternSyntax.self)?.identifier.text {
            if refs.contains(key) {
                guard assigned.contains(key) || (variable.bindingSpecifier.text == "let" && binding.initializer != nil) else {
                    out.error = "Factory dependency \(key) is mutable or uninitialized"
                    return out
                }
                refs.remove(key)
                refs.formUnion(inputNames(binding))
            } else { out.remove(statement) }
        } else {
            let effects=Writes(viewMode:.sourceAccurate)
            effects.walk(statement)
            if effects.exits {
                out.error = "Unexpected return before factory construction"
                return out
            }
            let needed = refs.intersection(local).intersection(effects.names)
            if needed.isEmpty {
                out.remove(statement)
            } else {
                guard statement.item.as(ExpressionStmtSyntax.self)?.expression.is(IfExprSyntax.self) == true
                        || statement.item.is(IfExprSyntax.self) else {
                    out.error = "Unsupported factory write to " + needed.sorted().joined(separator: ", ")
                    return out
                }
                assigned.formUnion(needed)
                refs.formUnion(inputNames(statement))
            }
        }
    }
    out.keepParameters(function.signature.parameterClause.parameters, refs)
    return out
}

private func inputProjection(_ file: SourceFileSyntax, _ args: [String]) -> [InputProjection] {
    let type = args[2], factory = args[3], fields = Set(args[4].split(separator: ",").map(String.init))
    var result = [InputProjection]()
    for statement in file.statements {
        let value = statement.item
        if let item = value.as(ClassDeclSyntax.self), item.name.text == type {
            result.append(projectRecord(item.memberBlock, type, fields))
        }
        if let item = value.as(StructDeclSyntax.self), item.name.text == type {
            result.append(projectRecord(item.memberBlock, type, fields))
        }
        if let item = value.as(FunctionDeclSyntax.self), item.name.text == factory {
            result.append(projectFactory(item, type, fields))
        }
    }
    return result
}

// When a consumer needs only "Outer.Option", the enclosing symbol can be
// retained as a namespace. Include nested siblings used by that option.
private func namespaceProjection(_ file:SourceFileSyntax,_ target:String,_ candidates:Set<String>) -> [InputProjection] {
    var result=[InputProjection]()
    for statement in file.statements {
        let block:MemberBlockSyntax
        let inheritance:InheritanceClauseSyntax?
        if let decl=statement.item.as(StructDeclSyntax.self),decl.name.text==target,decl.genericParameterClause==nil {
            block=decl.memberBlock; inheritance=decl.inheritanceClause
        } else if let decl=statement.item.as(ClassDeclSyntax.self),decl.name.text==target,decl.genericParameterClause==nil {
            block=decl.memberBlock; inheritance=decl.inheritanceClause
        } else if let decl=statement.item.as(EnumDeclSyntax.self),decl.name.text==target,decl.genericParameterClause==nil {
            block=decl.memberBlock; inheritance=decl.inheritanceClause
        } else { continue }
        var nested=[String:MemberBlockItemSyntax]()
        for m in block.members {
            if let d=m.decl.as(EnumDeclSyntax.self) { nested[d.name.text]=m }
            if let d=m.decl.as(ClassDeclSyntax.self) { nested[d.name.text]=m }
            if let d=m.decl.as(StructDeclSyntax.self) { nested[d.name.text]=m }
            if let d=m.decl.as(TypeAliasDeclSyntax.self) { nested[d.name.text]=m }
        }
        guard !candidates.isEmpty,candidates.isSubset(of:nested.keys) else { continue }
        var names=candidates
        while true {
            var next=names
            for key in names {
                guard let m=nested[key] else { continue }
                let refs=inputNames(m)
                // A reference back to the enclosing object needs its value layout.
                if refs.contains(target) { return [] }
                next.formUnion(refs.intersection(nested.keys))
            }
            if next==names { break }
            names=next
        }
        let keep=Set(names.compactMap { nested[$0]?.id })
        var out=InputProjection(name:target,fields:names.sorted())
        if let clause=inheritance { out.remove(clause) }
        for item in block.members where !keep.contains(item.id) { out.remove(item) }
        result.append(out)
    }
    return result
}
