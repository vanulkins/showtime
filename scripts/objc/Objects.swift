import Foundation
import STBridge

/// An owned GNUstep object. Values cross the runtime boundary as UTF-8 data.
open class STObject:NSObject {
    public let handle: UnsafeMutableRawPointer

    public init(retained: UnsafeMutableRawPointer?) {
        guard let value = retained else { fatalError("Missing Objective-C object") }
        handle = value
    }

    public convenience init(_ name: String) {
        self.init(retained: st_create(name))
    }

    deinit { st_release(handle) }

    @discardableResult public func send(_ selector: String) -> Bool {
        st_send(handle, selector) != 0
    }

    public func set(_ key: String, _ value: Any) throws {
        let data = try JSONSerialization.data(withJSONObject: [value])
        if st_set(handle, key, String(decoding: data, as: UTF8.self)) == 0 {
            throw NSError(domain:"STBridge.set", code:1)
        }
    }

    private func decode(_ ptr: UnsafeMutablePointer<CChar>?) throws -> Any {
        guard let ptr else { throw NSError(domain:"STBridge.read", code:1) }
        defer { st_free(ptr) }
        return try JSONSerialization.jsonObject(with: Data(String(cString:ptr).utf8))
    }

    public func get(_ key: String) throws -> Any {
        let array = try decode(st_get(handle,key)) as! [Any]
        return array[0]
    }

    @discardableResult public func tap(_ point: CGPoint) -> Bool {
        st_tap(handle, point.x, point.y) != 0
    }

    public func snapshot() throws -> [String:Any] {
        try decode(st_tree(handle)) as! [String:Any]
    }
}

func stSample(_ name: String, _ object: STObject) throws {
    stSamples.append(["name":name, "tree":try object.snapshot()])
}

public func stWithData<T>(_ data: Data?, _ body: (UnsafeRawPointer?, UInt) -> T) -> T {
    guard let data else { return body(nil, 0) }
    return data.withUnsafeBytes { raw in
        body(raw.baseAddress, UInt(raw.count))
    }
}

private func stJSONValue(_ value: Any) -> Any? {
    if let v = value as? String { return v }
    if let v = value as? Bool { return v }
    if let v = value as? Int { return v }
    if let v = value as? Int8 { return Int(v) }
    if let v = value as? Int16 { return Int(v) }
    if let v = value as? Int32 { return Int(v) }
    if let v = value as? Int64 { return Int(v) }
    if let v = value as? UInt8 { return Int(v) }
    if let v = value as? UInt16 { return Int(v) }
    if let v = value as? UInt32 { return Int(v) }
    if let v = value as? UInt64 { return v <= UInt64(Int.max) ? Int(v) : String(v) }
    if let v = value as? UInt { return v <= UInt(Int.max) ? Int(v) : String(v) }
    if let v = value as? Float { return Double(v) }
    if let v = value as? Double { return v }
    if let v = value as? [Any] {
        var result: [Any] = []
        for item in v {
            guard let normalized = stJSONValue(item) else { return nil }
            result.append(normalized)
        }
        return result
    }
    if let v = value as? [AnyHashable: Any] {
        var result: [String: Any] = [:]
        for (key, item) in v {
            guard let raw = stJSONValue(key.base), let name = raw as? String,
                  let normalized = stJSONValue(item) else { return nil }
            result[name] = normalized
        }
        return result
    }
    return nil
}

public func stDictionaryJSON(_ value: [AnyHashable: Any]?) -> String {
    guard let value else { return "" }
    var pairs: [[Any]] = []
    for (key, item) in value {
        guard let name = stJSONValue(key.base), let normalized = stJSONValue(item) else {
            preconditionFailure("Unsupported NSDictionary value")
        }
        pairs.append([name, normalized])
    }
    let data = try! JSONSerialization.data(withJSONObject: pairs, options: [])
    return String(decoding: data, as: UTF8.self)
}