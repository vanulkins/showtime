import Foundation
#if ST_SEPARATE_MODULES
import AudioToolbox
#endif

public struct CHHapticEventParameter {
    public enum ID: String { case hapticIntensity, hapticSharpness }
    let id: ID
    let value: Float
    public init(parameterID: ID, value: Float) { id = parameterID; self.value = value }
}
public struct CHHapticEvent {
    public enum EventType: String { case hapticContinuous, hapticTransient }
    let type: EventType
    let parameters: [CHHapticEventParameter]
    let time, duration: Double
    public init(eventType: EventType, parameters: [CHHapticEventParameter], relativeTime: Double, duration: Double = 0) {
        type = eventType
        self.parameters = parameters
        time = relativeTime
        self.duration = duration
    }
}
private enum PatternError: Error { case invalidPattern, stopped }
public struct CHHapticPattern {
    let events: [CHHapticEvent]
    public init(events: [CHHapticEvent], parameters: [CHHapticEventParameter]) throws {
        guard parameters.isEmpty, events.allSatisfy({ $0.time >= 0 && $0.duration >= 0 }) else {
            throw PatternError.invalidPattern
        }
        self.events = events
    }
}
public final class CHHapticEngine {
    fileprivate var running = false
    public init() throws {}
    public func makePlayer(with pattern: CHHapticPattern) throws -> CHHapticPatternPlayer {
        CHHapticPatternPlayer(self,pattern)
    }
    public func start() throws { running = true }
    public func stop(completionHandler: ((Error?) -> Void)?) {
        running = false
        STFeedback.record("hapticStop",[:])
        completionHandler?(nil)
    }
}
public final class CHHapticPatternPlayer {
    private let engine: CHHapticEngine
    private let pattern: CHHapticPattern
    fileprivate init(_ engine: CHHapticEngine, _ pattern: CHHapticPattern) {
        self.engine = engine
        self.pattern = pattern
    }
    public func start(atTime time: Double) throws {
        guard engine.running else { throw PatternError.stopped }
        guard time == 0 else { throw PatternError.invalidPattern }
        for event in pattern.events {
            var data: [String:Any] = ["duration":event.duration]
            for p in event.parameters { data[p.id.rawValue] = p.value }
            STFeedback.record(event.type.rawValue,data,offset:event.time)
        }
    }
}
