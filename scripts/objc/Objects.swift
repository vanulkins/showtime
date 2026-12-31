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
