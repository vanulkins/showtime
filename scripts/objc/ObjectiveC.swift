import Foundation

public enum objc_AssociationPolicy {
    case OBJC_ASSOCIATION_RETAIN_NONATOMIC, OBJC_ASSOCIATION_RETAIN
    case OBJC_ASSOCIATION_COPY_NONATOMIC, OBJC_ASSOCIATION_COPY
}

// A Swift owner holds its own values so release is synchronous and keys
// cannot outlive the owner or collide with a later allocation at that address.
public final class STAssociations {
    private let lock = NSRecursiveLock()
    fileprivate var storage: [UnsafeRawPointer: Any] = [:]
    public init() {}
    fileprivate func locked<T>(_ body: () -> T) -> T {
        lock.lock()
        defer { lock.unlock() }
        return body()
    }
}
public protocol STAssociated: AnyObject {
    var stAssociations: STAssociations { get }
}
public func objc_getAssociatedObject(_ object: STAssociated, _ key: UnsafeRawPointer) -> Any? {
    let a = object.stAssociations
    return a.locked { a.storage[key] }
}
public func objc_setAssociatedObject(_ object: STAssociated, _ key: UnsafeRawPointer,
                                     _ value: Any?, _ policy: objc_AssociationPolicy) {
    let a = object.stAssociations
    let retained: Any?
    switch policy {
    case .OBJC_ASSOCIATION_RETAIN_NONATOMIC, .OBJC_ASSOCIATION_RETAIN:
        retained = value
    case .OBJC_ASSOCIATION_COPY_NONATOMIC, .OBJC_ASSOCIATION_COPY:
        retained = value.map { ($0 as! NSCopying).copy(with:nil) }
    }
    a.locked { a.storage[key] = retained }
}
public func objc_removeAssociatedObjects(_ object: STAssociated) {
    let a = object.stAssociations
    a.locked { a.storage.removeAll() }
}
