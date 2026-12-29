#if os(Linux)
@_exported import Foundation
@_exported import CoreFoundation

public let kCVPixelFormatType_32ARGB: UInt32 = 32
public let kCVPixelFormatType_32BGRA: UInt32 = 0x42475241
public let kCVPixelBufferIOSurfacePropertiesKey = "IOSurfaceProperties"
public let kCMSampleAttachmentKey_DisplayImmediately = "DisplayImmediately"

public struct CVPixelBufferLockFlags: OptionSet {
    public let rawValue: UInt64
    public init(rawValue: UInt64) { self.rawValue = rawValue }
    public static let readOnly = Self(rawValue: 1)
}

public typealias CVPixelBufferReleaseBytesCallback = (UnsafeMutableRawPointer?, UnsafeRawPointer?) -> Void

public final class CVPixelBuffer {
    fileprivate let width, height, stride: Int
    fileprivate let format: UInt32
    fileprivate let bytes: UnsafeMutableRawPointer
    fileprivate var depth = 0
    fileprivate let lock = NSRecursiveLock()
    private let release: () -> Void

    fileprivate init?(_ w: Int, _ h: Int, _ format: UInt32, _ stride: Int,
                      _ data: UnsafeMutableRawPointer?, _ callback: CVPixelBufferReleaseBytesCallback?,
                      _ ref: UnsafeMutableRawPointer?) {
        guard w > 0, h > 0, w <= stride / 4, stride <= Int.max / h,
              format == kCVPixelFormatType_32ARGB || format == kCVPixelFormatType_32BGRA else { return nil }
        width = w
        height = h
        self.format = format
        self.stride = stride
        if let data {
            bytes = data
            release = { callback?(ref, data) }
        } else {
            guard let storage = calloc(h, stride) else { return nil }
            bytes = storage
            release = { free(storage) }
        }
    }
    deinit { release() }
}

@discardableResult public func CVPixelBufferCreate(_ allocator: CFAllocator?, _ w: Int, _ h: Int,
    _ format: UInt32, _ options: NSDictionary?, _ out: inout CVPixelBuffer?) -> Int32 {
    guard allocator == nil, w > 0, w <= Int.max / 4 else { return -6661 }
    out = CVPixelBuffer(w,h,format,w*4,nil,nil,nil)
    return out == nil ? -6661 : 0
}
@discardableResult public func CVPixelBufferCreateWithBytes(_ allocator: CFAllocator?, _ w: Int, _ h: Int,
    _ format: UInt32, _ bytes: UnsafeMutableRawPointer, _ stride: Int,
    _ callback: CVPixelBufferReleaseBytesCallback?, _ ref: UnsafeMutableRawPointer?,
    _ options: NSDictionary?, _ out: inout CVPixelBuffer?) -> Int32 {
    guard allocator == nil else { return -6661 }
    out = CVPixelBuffer(w,h,format,stride,bytes,callback,ref)
    return out == nil ? -6661 : 0
}
@discardableResult public func CVPixelBufferLockBaseAddress(_ b: CVPixelBuffer, _ flags: CVPixelBufferLockFlags) -> Int32 {
    b.lock.lock()
    b.depth += 1
    return 0
}
@discardableResult public func CVPixelBufferUnlockBaseAddress(_ b: CVPixelBuffer, _ flags: CVPixelBufferLockFlags) -> Int32 {
    guard b.lock.try() else { return -6661 }
    defer { b.lock.unlock() }
    guard b.depth > 0 else { return -6661 }
    b.depth -= 1
    b.lock.unlock()
    return 0
}
public func CVPixelBufferGetBaseAddress(_ b: CVPixelBuffer) -> UnsafeMutableRawPointer? { b.bytes }
public func CVPixelBufferGetBytesPerRow(_ b: CVPixelBuffer) -> Int { b.stride }
public func CVPixelBufferGetWidth(_ b: CVPixelBuffer) -> Int { b.width }
public func CVPixelBufferGetHeight(_ b: CVPixelBuffer) -> Int { b.height }
public func CVPixelBufferGetPixelFormatType(_ b: CVPixelBuffer) -> UInt32 { b.format }

public struct CMTime: Equatable {
    public let value: Int64
    public let timescale: Int32
    public var seconds: Double { Double(value) / Double(timescale) }
}
public func CMTimeMake(value: Int64, timescale: Int32) -> CMTime { CMTime(value:value, timescale:timescale) }
public struct CMSampleTimingInfo {
    public var duration, presentationTimeStamp, decodeTimeStamp: CMTime
    public init(duration: CMTime, presentationTimeStamp: CMTime, decodeTimeStamp: CMTime) {
        self.duration = duration
        self.presentationTimeStamp = presentationTimeStamp
        self.decodeTimeStamp = decodeTimeStamp
    }
}
public struct CMVideoFormatDescription: Equatable {
    fileprivate let width, height: Int
    fileprivate let format: UInt32
    fileprivate init(_ b: CVPixelBuffer) { width = b.width; height = b.height; format = b.format }
}
@discardableResult public func CMVideoFormatDescriptionCreateForImageBuffer(allocator: CFAllocator?,
    imageBuffer: CVPixelBuffer, formatDescriptionOut: inout CMVideoFormatDescription?) -> Int32 {
    guard allocator == nil else { return -50 }
    formatDescriptionOut = CMVideoFormatDescription(imageBuffer)
    return 0
}
public final class CMSampleBuffer {
    public let imageBuffer: CVPixelBuffer
    public let timing: CMSampleTimingInfo
    fileprivate var attachments: NSArray?
    fileprivate init(_ buffer: CVPixelBuffer, _ timing: CMSampleTimingInfo) {
        self.imageBuffer = buffer
        self.timing = timing
    }
}
@discardableResult public func CMSampleBufferCreateForImageBuffer(allocator: CFAllocator?,
    imageBuffer: CVPixelBuffer, dataReady: Bool, makeDataReadyCallback: ((CMSampleBuffer, UnsafeMutableRawPointer?) -> Int32)?,
    refcon: UnsafeMutableRawPointer?, formatDescription: CMVideoFormatDescription,
    sampleTiming: inout CMSampleTimingInfo, sampleBufferOut: inout CMSampleBuffer?) -> Int32 {
    guard allocator == nil, formatDescription == CMVideoFormatDescription(imageBuffer) else { return -50 }
    let sample = CMSampleBuffer(imageBuffer,sampleTiming)
    if !dataReady {
        guard let callback = makeDataReadyCallback else { return -50 }
        let status = callback(sample,refcon)
        if status != 0 { return status }
    }
    sampleBufferOut = sample
    return 0
}
// NSArray's value bridging otherwise converts the mutable attachment to a Swift Dictionary.
private final class STSampleArray: NSArray {
    let attributes = NSMutableDictionary()
    override var count:Int { 1 }
    override func object(at index:Int) -> Any {
        precondition(index == 0)
        return attributes
    }
}
public func CMSampleBufferGetSampleAttachmentsArray(_ sample: CMSampleBuffer, createIfNecessary: Bool) -> NSArray? {
    if createIfNecessary && sample.attachments == nil { sample.attachments = STSampleArray() }
    return sample.attachments
}
#endif
