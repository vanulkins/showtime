import Foundation

public struct UTType: Hashable {
    public let identifier: String
    public init?(_ identifier:String) {
        guard identifier.contains("."), !identifier.contains(" ") else { return nil }
        self.identifier = identifier
    }
    private static let types: [String:[String]] = [
        "public.png":["png"], "public.jpeg":["jpg","jpeg"], "public.heic":["heic","heif"],
        "com.compuserve.gif":["gif"], "org.webmproject.webp":["webp"],
        "public.tiff":["tiff","tif"], "com.microsoft.bmp":["bmp"]
    ]
    public init?(filenameExtension ext:String) {
        guard let type = Self.types.first(where:{ $0.value.contains(ext.lowercased()) }) else { return nil }
        identifier = type.key
    }
    public var preferredFilenameExtension: String? { Self.types[identifier]?.first }
    public static let jpeg = UTType("public.jpeg")!
    public static let png = UTType("public.png")!
    public static let gif = UTType("com.compuserve.gif")!
    public static let heic = UTType("public.heic")!
    public static let webP = UTType("org.webmproject.webp")!
    public static let image = UTType("public.image")!
    public func conforms(to other:Self) -> Bool {
        self == other || (other == .image && Self.types[identifier] != nil)
    }
}
