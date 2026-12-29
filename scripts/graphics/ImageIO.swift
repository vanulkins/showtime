@_exported import Foundation
@_exported import CoreGraphics

public enum CGImagePropertyOrientation: UInt32 {
    case up = 1, upMirrored, down, downMirrored, leftMirrored, right, rightMirrored, left
}
public let kCGImageSourceShouldCache = "ShouldCache"
public let kCGImageSourceShouldCacheImmediately = "ShouldCacheImmediately"
public let kCGImagePropertyPixelWidth = "PixelWidth"
public let kCGImagePropertyPixelHeight = "PixelHeight"
public let kCGImagePropertyOrientation = "Orientation"
public let kCGImagePropertyTIFFDictionary = "{TIFF}"
public let kCGImagePropertyTIFFTileWidth = "TileWidth"
public let kCGImagePropertyTIFFTileLength = "TileLength"
public let kCGImagePropertyPNGDictionary = "{PNG}"
public let kCGImagePropertyPNGInterlaceType = "InterlaceType"
public let kCGImagePropertyAPNGDelayTime = "DelayTime"
public let kCGImagePropertyAPNGUnclampedDelayTime = "UnclampedDelayTime"
public let kCGImagePropertyAPNGFrameInfoArray = "FrameInfoArray"
public let kCGImagePropertyAPNGLoopCount = "LoopCount"
public let kCGImageSourceCreateThumbnailFromImageAlways = "CreateThumbnailFromImageAlways"
public let kCGImageSourceCreateThumbnailFromImageIfAbsent = "CreateThumbnailFromImageIfAbsent"
public let kCGImageSourceCreateThumbnailWithTransform = "CreateThumbnailWithTransform"
public let kCGImageSourceThumbnailMaxPixelSize = "ThumbnailMaxPixelSize"

private func convert(_ data:Data,_ op:String,_ index:Int = 0,_ extent:Int = 0,_ orient:Bool = false) -> Data? {
    guard !data.isEmpty, data.count <= 64 * 1024 * 1024 else { return nil }
    let env = ProcessInfo.processInfo.environment
    guard let python = env["ST_PYTHON"], let decoder = env["ST_IMAGE_IO"] else { return nil }
    let p = Process(), input = Pipe(), output = Pipe()
    p.executableURL = URL(fileURLWithPath:python)
    p.arguments = [decoder,op,String(index),String(extent),orient ? "1" : "0"]
    p.standardInput = input
    p.standardOutput = output
    do {
        try p.run()
        try input.fileHandleForWriting.write(contentsOf:data)
        try input.fileHandleForWriting.close()
        let bytes = output.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return p.terminationStatus == 0 ? bytes : nil
    } catch { if p.isRunning { p.terminate() }; return nil }
}
public final class CGImageSource {
    fileprivate let data: Data
    fileprivate let properties: NSDictionary
    fileprivate let type: String
    fileprivate let count: Int
    fileprivate init?(_ bytes:Data) {
        guard let info = convert(bytes,"info"),
              let values = try? JSONSerialization.jsonObject(with:info) as? [String:Any],
              let props = values["properties"] as? NSDictionary, let type = values["type"] as? String,
              let count = values["count"] as? Int else { return nil }
        data = bytes
        properties = props
        self.type = type
        self.count = count
    }
}
public func CGImageSourceCreateWithData(_ data:Data,_ options:NSDictionary?) -> CGImageSource? {
    CGImageSource(data)
}
public func CGImageSourceGetType(_ s:CGImageSource) -> String? { s.type }
public func CGImageSourceGetCount(_ s:CGImageSource) -> Int { s.count }
public func CGImageSourceCopyPropertiesAtIndex(_ s:CGImageSource,_ index:Int,_ options:NSDictionary?) -> NSDictionary? {
    index == 0 ? s.properties : nil
}
public func CGImageSourceCopyProperties(_ s:CGImageSource,_ options:NSDictionary?) -> NSDictionary? { s.properties }
public func CGImageSourceCreateImageAtIndex(_ s:CGImageSource,_ index:Int,_ options:NSDictionary?) -> CGImage? {
    guard index >= 0, index < s.count, let bytes = convert(s.data,"decode",index) else { return nil }
    return CGImage(png:bytes)
}
public func CGImageSourceCreateThumbnailAtIndex(_ s:CGImageSource,_ index:Int,_ options:NSDictionary?) -> CGImage? {
    let extent = (options?[kCGImageSourceThumbnailMaxPixelSize] as? NSNumber)?.intValue ?? 0
    let rotate = options?[kCGImageSourceCreateThumbnailWithTransform] as? Bool ?? false
    guard index >= 0, index < s.count, extent >= 0,
          let bytes = convert(s.data,"decode",index,extent,rotate) else { return nil }
    return CGImage(png:bytes)
}
