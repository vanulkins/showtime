// Static projection of an explicitly selected, immutable constructor input.
// Return deletion ranges in the pinned source. No value or expression is synthesized.
import Foundation
import SwiftSyntax
import SwiftParser

private struct InputProjection: Encodable {
    let name: String
    let fields: [String]
    var removed = [[Int]]()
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
            out.keepParameters(parameters, names)
            for item in body.statements {
                // Only direct, non-transformed parameters are eligible for narrowing.
                if let seq = item.item.as(SequenceExprSyntax.self), seq.elements.count == 3,
                   let lhs = seq.elements.first?.as(MemberAccessExprSyntax.self),
                   lhs.base?.trimmedDescription == "self", names.contains(lhs.declName.baseName.text),
                   seq.elements.dropFirst().first?.is(AssignmentExprSyntax.self) == true,
                   let rhs = seq.elements.last?.as(DeclReferenceExprSyntax.self),
                   rhs.baseName.text == lhs.declName.baseName.text {
                    assignments.insert(rhs.baseName.text)
                } else {
                    if !names.isDisjoint(with: identifiers(item)) {
                        out.error = "A projected initializer value has other dependencies"
                    }
                    out.remove(item)
                }
            }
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
    for statement in body.statements.dropLast().reversed() {
        if let variable = statement.item.as(VariableDeclSyntax.self), variable.bindings.count == 1,
           let binding = variable.bindings.first,
           let key = binding.pattern.as(IdentifierPatternSyntax.self)?.identifier.text {
            if refs.contains(key) {
                guard variable.bindingSpecifier.text == "let", binding.initializer != nil else {
                    out.error = "Factory dependency \(key) is mutable or uninitialized"
                    return out
                }
                refs.remove(key)
                refs.formUnion(inputNames(binding))
            } else { out.remove(statement) }
        } else {
            if !refs.intersection(local).isDisjoint(with: inputNames(statement)) || statement.item.is(ReturnStmtSyntax.self) {
                out.error = "Factory has control flow involving projected fields"
                return out
            }
            out.remove(statement)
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
