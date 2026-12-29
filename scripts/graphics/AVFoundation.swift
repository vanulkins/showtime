@_exported import CoreMedia
@_exported import CoreGraphics
import UIKit

/// CPU output for already decoded, premultiplied 32-bit image samples.
open class AVSampleBufferDisplayLayer: CALayer {
    public enum Status { case unknown, rendering, failed }
    public private(set) var status: Status = .unknown
    public var isReadyForMoreMediaData: Bool { status != .failed }
    public private(set) var presentationTimeStamp: CMTime?
    public func enqueue(_ sample: CMSampleBuffer) {
        let b = sample.imageBuffer
        let w = CVPixelBufferGetWidth(b), h = CVPixelBufferGetHeight(b)
        let format = CVPixelBufferGetPixelFormatType(b)
        guard let ctx = CGContext(stWidth:w,height:h), let dest = ctx.data,
              CVPixelBufferLockBaseAddress(b,.readOnly) == 0 else { status = .failed; return }
        defer { CVPixelBufferUnlockBaseAddress(b,.readOnly) }
        guard let bytes = CVPixelBufferGetBaseAddress(b) else { status = .failed; return }
        for y in 0..<h {
            let input = bytes.advanced(by:y*CVPixelBufferGetBytesPerRow(b)).assumingMemoryBound(to:UInt8.self)
            let output = dest.advanced(by:y*ctx.bytesPerRow).assumingMemoryBound(to:UInt8.self)
            if format == kCVPixelFormatType_32BGRA { output.update(from:input,count:4*w) }
            else {
                for i in stride(from:0,to:w*4,by:4) {
                    output[i] = input[i+3]; output[i+1] = input[i+2]
                    output[i+2] = input[i+1]; output[i+3] = input[i]
                }
            }
        }
        ctx.stMarkDirty()
        contents = ctx.makeImage()
        presentationTimeStamp = sample.timing.presentationTimeStamp
        status = .rendering
    }
    public func flush() { status = .unknown; presentationTimeStamp = nil }
    public func flushAndRemoveImage() { flush(); contents = nil }
}
