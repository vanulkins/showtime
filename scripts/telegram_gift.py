"""GiftViewScreen for a saved contact's unlisted collectible, default context actions."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from media_io import sha256
from phone_ui import View, font
from source_art import blob, decode
from telegram_ui import BASE, N, THEME, find
from telegram_profile import catalog, string, WIDTH, HEIGHT

C = BASE + "Components/"
GIFT = C + "Gifts/GiftViewScreen/Sources/GiftViewScreen.swift"
TABLE = C + "Gifts/TableComponent/Sources/TableComponent.swift"
PEER = C + "Gifts/PeerTableCellComponent/Sources/PeerTableCellComponent.swift"
COMPOSITION = C + "Gifts/GiftAnimationComponent/Sources/GiftCompositionComponent.swift"
CTX = C + "ContextControllerImpl/Sources/"
STACK = CTX + "ContextControllerActionsStackNode.swift"
SHEET_MATCH = "let displaysHeaderButtons = isMyOwnedUniqueGift"
MENU_MATCH = "titleFrame.origin.x = iconSideInset + 40.0"


def require(repo, path, *terms):
    source = repo.read(path)
    for term in terms:
        if term not in source:
            raise ValueError(f"Reinspect {path} before rendering: {term}")
    return source


def menu_layout(repo):
    require(
        repo,
        CTX + "ContextControllerImpl.swift",
        "workaroundUseLegacyImplementation: Bool = false",
        "let sourceContainer = ContextSourceContainer(",
    )
    require(
        repo,
        CTX + "ContextSourceContainer.swift",
        "case let .reference(source):",
        "let presentationNode = ContextControllerExtractedPresentationNode(",
    )
    presentation = require(
        repo,
        CTX + "ContextControllerExtractedPresentationNode.swift",
        "self.actionsStackNode = ContextControllerActionsStackNodeImpl(",
    )
    source = require(
        repo,
        STACK,
        MENU_MATCH,
        "x: iconSideInset + floor((standardIconWidth - iconSize.width)",
        "minSize.height += verticalInset * 2.0",
        "minSize.height += titleSize.height",
    )
    inset = float(find(source, r"let iconSideInset: CGFloat = " + N))
    icon = float(find(source, r"let standardIconWidth: CGFloat = " + N))
    return dict(
        iconX=inset + icon / 2,
        textX=inset + 40,
        width=float(find(source, r"minimumListWidth \?\? " + N)),
        edge=float(find(presentation, r"case \.reference:\s+actionsEdgeInset = " + N)),
        gap=float(find(presentation, r"var contentActionsSpacing: CGFloat = " + N)),
        row=20 + 2 * float(find(source, r"let verticalInset: CGFloat = " + N)),
        padding=float(find(source, r"let verticalInset: CGFloat = (10\.0)")),
        radius=float(find(source, r"cornerRadius: min\(" + N + r", size.height \* 0.5\)")),
    )


def table_layout(repo):
    table = require(
        repo,
        TABLE,
        "textColor: context.component.theme.list.itemPrimaryTextColor",
        "leftColumnBackground",
        "leftColumnWidth + valueInsets.left",
    )
    peer = require(repo, PEER, "component.theme.list.itemAccentColor")
    gift = require(
        repo,
        GIFT,
        SHEET_MATCH,
        "headerHeight = 240.0",
        "descriptionText = name",
        "PeerTableCellComponent(",
        "Gift_Unique_Issued",
        "var itemSpacing: CGFloat = 4.0",
        "var itemAlignment: HStackAlignment = .left",
        "textColor: tableTextColor",
        "source: .reference(GiftViewContextReferenceContentSource",
        "uniqueGift.minOfferStars != nil",
    )
    require(repo, COMPOSITION, "let iconSize = CGSize(width: 136.0", "y: 88.0 + offset.y")
    return dict(
        side=float(find(gift, r"let sideInset: CGFloat = " + N + r" \+ environment.safeInsets.left")),
        radius=float(find(table, r"let borderRadius: CGFloat = " + N)),
        pad=float(find(table, r"let horizontalPadding: CGFloat = " + N)),
        minimum=float(find(table, r"leftColumnWidth = max\(" + N)),
        row=max(
            float(find(table, r"let rowHeight = max\(" + N)),
            18 + 2 * float(find(table, r"let verticalPadding: CGFloat = " + N)),
        ),
        avatar=float(find(peer, r"let avatarSize = CGSize\(width: " + N)),
        spacing=float(find(peer, r"let spacing: CGFloat = " + N)),
    )


def text(view, x, y, value, pt=15, color="black", weight=400, align="ls"):
    view.text(x, y + 0.34 * pt, value, pt, weight, color, align)


def measure(v, value, pt):
    return font(v.face, round(pt * v.s), max(14, pt), 400).getlength(value) / v.s


def icon(repo, v, name, x, y, color, animated=False):
    import pypdfium2 as pdf

    if animated:
        data = blob(repo, BASE + "Resources/Animations/" + name + ".json")
        art = decode(data, ".json", v.xy(32, 32), 0, color)
    else:
        data = blob(repo, catalog(repo, name))
        with pdf.PdfDocument(data) as doc:
            size = v.xy(*doc[0].get_size())
        art = decode(data, ".pdf", size, 0, color)
    cx, cy = v.xy(x, y)
    v.image.alpha_composite(art, (cx - art.width // 2, cy - art.height // 2))


def sheet(repo, gift, scale):
    m = table_layout(repo)
    data = gift.get("details")
    if not data or not data["title"].endswith(" #" + str(gift["number"])):
        raise ValueError("Fetch the exact collectible again with telegram_media.py in a new directory")
    from telegram_media import identity

    if identity(gift) != gift.get("identity"):
        raise ValueError("Collectible attributes or assets changed. Rebuild from telegram_media.py")
    for field in ("model", "pattern"):
        if sha256(Path(gift[field])) != gift[field + "_sha256"]:
            raise ValueError("Original gift artwork changed")
    source = require(
        repo,
        GIFT,
        'content: .animation("anim_morewide")',
        '"Navigation/Close"',
        "y: uniqueGift != nil ? 190.0",
        "207.0 + descriptionOffset",
        "table.size.height + 23.0",
    )
    theme = repo.read(THEME)
    accent = "#" + find(theme, r"defaultDayAccentColor = UIColor\(rgb: 0x(\w{6})")
    left = "#" + find(
        theme, r"itemInputField: PresentationInputFieldTheme\(backgroundColor: UIColor\(rgb: 0x(\w{6})"
    )
    # Day theme, five single-line rows, home indicator safe inset 34 pt.
    side, pad, row = m["side"], m["pad"], m["row"]
    top = 240 + 16
    button = top + 5 * row + 23
    v = View(WIDTH, int(button + 52 + 5 + 34), "white", scale)
    size = v.xy(WIDTH, 240)
    bg = ImageOps.colorize(Image.radial_gradient("L").resize(size), gift["inner"], gift["outer"])
    v.image.paste(bg, (0, 0))
    with Image.open(gift["pattern"]) as pattern:
        mask = pattern.getchannel("A")
    # Approximate the radial decoration. Never substitute emoji or redraw the actual model.
    for i in range(5):
        for j in range(8):
            x, y = 18 + j * 51 + (i % 2) * 18, 19 + i * 46
            if (x - 201) ** 2 + (y - 88) ** 2 < 85**2 or (y > 168 and abs(x - 201) < 110):
                continue
            d = 19 if j % 2 else 24
            a = mask.resize(v.xy(d, d)).point(lambda z: z * 0.22)
            v.image.paste(gift["patternColor"], v.xy(x - d / 2, y - d / 2), a)
    art = decode(Path(gift["model"]).read_bytes(), ".tgs", v.xy(136, 136), gift["frame"])
    v.image.alpha_composite(art, v.xy(133, 20))
    text(v, 201, 190, data["title"], 20, "white", 700, "ms")
    text(v, 201, 216, data["Model"][0], 15, "white", 400, "ms")
    for cx in (38, 364):
        overlay = Image.new("RGBA", v.xy(44, 44))
        ImageDraw.Draw(overlay).ellipse(
            (0, 0, overlay.width - 1, overlay.height - 1), fill=(255, 255, 255, 50)
        )
        v.image.alpha_composite(overlay, v.xy(cx - 22, 16))
    icon(repo, v, "Navigation/Close", 38, 38, "white")
    icon(repo, v, "anim_morewide", 364, 38, "white", True)
    labels = [
        string(repo, "Gift.Unique." + k) for k in ("Owner", "Model", "Backdrop", "Symbol", "Availability")
    ]
    split = side + max(m["minimum"], max(measure(v, t, 15) for t in labels) + 2 * pad)
    height = row * 5
    border = "#dedee0"
    v.box(side, top, WIDTH - 2 * side, height, m["radius"], left)
    v.box(split - 16, top, WIDTH - side - split + 16, height, m["radius"], "white")
    v.draw.rectangle(v.xy(split - 16, top, split, top + height), fill=left)
    v.box(side, top, WIDTH - 2 * side, height, m["radius"], None, border)
    v.draw.line(v.xy(split, top, split, top + height), fill=border, width=scale)
    for i, label in enumerate(labels):
        y = top + row * i
        if i:
            v.draw.line(v.xy(side, y, WIDTH - side, y), fill=border, width=scale)
        y += row / 2
        text(v, side + pad, y, label)
        x = split + pad
        if i == 0:
            d = m["avatar"]
            av = ImageOps.colorize(Image.linear_gradient("L").resize(v.xy(d, d)), "#82b1ff", "#665fff")
            a = Image.new("L", av.size)
            ImageDraw.Draw(a).ellipse((0, 0, av.width - 1, av.height - 1), 255)
            v.image.paste(av, v.xy(x, y - d / 2), a)
            text(v, x + d / 2, y, "AR", 10, "white", 600, "ms")
            text(v, x + d + m["spacing"], y, "Alex River", 15, accent)
        elif i < 4:
            value, rarity = data[("Model", "Backdrop", "Symbol")[i - 1]]
            text(v, x, y, value)
            bx = x + measure(v, value, 15) + 4
            w = measure(v, rarity, 11) + 12
            if bx + w > WIDTH - side - pad:
                raise ValueError("Reflow this long attribute using the multi-line table branch")
            v.box(bx, y - 9, w, 18, 9, "#e5f3ff")
            text(v, bx + w / 2, y, rarity, 11, accent, 400, "ms")
        else:
            amount = "/".join(f"{n:,}" for n in data["quantity"])
            text(v, x, y, string(repo, "Gift.Unique.Issued").replace("%@", amount))
    inset = float(find(source, r"innerDiameter: 52.0, sideInset: " + N))
    v.box(inset, button, WIDTH - 2 * inset, 52, 26, accent)
    text(v, 201, button + 26, string(repo, "Common.OK"), 17, "white", 600, "ms")
    mask = Image.new("L", v.image.size)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, v.image.width - 1, v.image.height + 40 * scale), 32 * scale, 255
    )
    v.image.putalpha(mask)
    return v.image


def menu(repo, scale, extra=None):
    m = menu_layout(repo)
    source = repo.read(GIFT)
    entries = []
    for key in ("CopyLink", "Share", "BuyOffer"):
        name = find(
            source,
            r"Gift_View_Context_"
            + key
            + r', icon: \{ theme in\s+return generateTintedImage\(image: UIImage\(bundleImageName: "([^"]+)"',
        )
        entries.append((string(repo, "Gift.View.Context." + key), name))
    if extra:
        entries.append((extra, "Wallet/Swap"))
    w, h = round(m["width"]), round(m["padding"] * 2 + m["row"] * len(entries))
    v = View(w, h, "#fafafa", scale)
    for i, (title, name) in enumerate(entries):
        cy = m["padding"] + m["row"] * (i + 0.5)
        if m["textX"] + measure(v, title, 17) > w - 18:
            raise ValueError("Extend the menu width for this localization")
        icon(repo, v, name, m["iconX"], cy, "black")
        text(v, m["textX"], cy, title, 17)
    mask = Image.new("L", v.image.size)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, v.image.width - 1, v.image.height - 1), m["radius"] * scale, 255
    )
    v.image.putalpha(mask)
    return v.image


def render(repo, part, scale):
    if part["kind"] == "telegram-gift-sheet":
        if part["source"] != GIFT or part["match"] != SHEET_MATCH:
            raise ValueError("Use GiftViewScreen for the collectible")
        return sheet(repo, part["gifts"][0], scale)
    if part["source"] != STACK or part["match"] != MENU_MATCH:
        raise ValueError("Use the active context stack")
    return menu(repo, scale)


def states(repo, profile, index):
    """Reuse the profile's own selected gift. The proposal is never in the baseline."""
    grid = next(part for part in profile["parts"] if part["kind"] == "telegram-grid")
    gift = grid["gifts"][index]
    card = sheet(repo, gift, 3)
    y = HEIGHT * 3 - card.height
    m = menu_layout(repo)
    x = round((WIDTH - m["edge"] - m["width"]) * 3)
    menu_y = y + round((16 + 44 + m["gap"]) * 3)
    parts = profile["parts"] + [
        dict(
            kind="telegram-gift-sheet",
            at=[0, y],
            gifts=[gift],
            source=GIFT,
            match=SHEET_MATCH,
            use="Other contact, unlisted, no gift message or fiat value",
        )
    ]
    actions = dict(
        kind="telegram-gift-menu",
        at=[x, menu_y],
        source=STACK,
        match=MENU_MATCH,
        use="Other peer allows offers, no theme or owner-only actions",
    )
    return [dict(profile, name="gift", parts=parts), dict(profile, name="menu", parts=parts + [actions])]
