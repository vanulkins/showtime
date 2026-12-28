// @source submodules/TelegramUI/Components/PeerInfo/PeerInfoPaneNode/Sources/ProfileV2Routing.swift:7-21
struct Device {
    enum Kind {case phone,tablet}
    var type = Kind.phone
}
struct Params {
    let size: CGSize
    let sideInset: CGFloat = 0
    let deviceMetrics = Device()
}
func frames(_ width: CGFloat, _ count:Int, _ buttons:Int) -> [String:Any] {
    let params = Params(size: CGSize(width:width,height:874))
    let starsProducts = Array(0..<count)
    let topInset: CGFloat = 0
    // @source submodules/TelegramUI/Components/PeerInfo/PeerInfoVisualMediaPaneNode/Sources/GiftsListView.swift:512-520
    // @source submodules/TelegramUI/Components/PeerInfo/PeerInfoVisualMediaPaneNode/Sources/GiftsListView.swift:523-523
    var cells:[[CGFloat]] = []
    for _ in starsProducts {
        cells.append([itemFrame.minX,itemFrame.minY,itemFrame.width,itemFrame.height])
        // @source submodules/TelegramUI/Components/PeerInfo/PeerInfoVisualMediaPaneNode/Sources/GiftsListView.swift:838-842
    }
    let containerInset:CGFloat=0, stripLeft:CGFloat=0, stripRight:CGFloat=0, backgroundHeight:CGFloat=0, bottomInset:CGFloat=0
    let buttonKeys = Array(0..<buttons)
    // @source submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift:2264-2265
    // @source submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift:2323-2325
    var controls:[[CGFloat]] = []
    for _ in buttonKeys.reversed() {
        // @source submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift:2353-2353
        controls.insert([buttonFrame.minX,buttonFrame.width,buttonFrame.height],at:0)
        // @source submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift:2436-2436
    }
    let experimental = profileHeaderLayout(ProfileHeaderLayoutInput(width:width,rowCenterY:86,sideInsetLeft:0,sideInsetRight:0,nameLineCount:1,hasLevel:false,buttonCount:buttons,cardRowHeights:[64,64,64]))
    return ["width":width,"grid":cells,"classicButtons":controls,"experimentalOnly":experimental.contentBottom]
}
let stResult: [String:Any] = ["defaultV2":ProfileV2Killswitch.opensProfileV2(debugFlag:false,botHasProfileWidget:false,appConfigurationValue:{_ in nil}),"cases":[frames(320,2,3),frames(402,6,5),frames(430,9,4),frames(650,10,5)]]
