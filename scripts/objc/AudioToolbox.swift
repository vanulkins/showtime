import Foundation

// Silent CPU hosts retain the timing of requests for the host to consume.
public typealias SystemSoundID = UInt32
public enum STFeedback {
    private static let lock = NSLock()
    private static var events: [[String:Any]] = []
    private static var time = 0.0
    public static func advance(to value: Double) {
        lock.lock()
        defer { lock.unlock() }
        time = value
    }
    public static func record(_ kind: String, _ details: [String:Any], offset: Double = 0) {
        lock.lock()
        defer { lock.unlock() }
        events.append(["time":time + offset, "kind":kind, "data":details])
    }
    public static func drain() -> [[String:Any]] {
        lock.lock()
        defer { events.removeAll(); lock.unlock() }
        return events
    }
}
public func AudioServicesPlaySystemSound(_ sound: SystemSoundID) {
    STFeedback.record("systemSound",["id":sound])
}
