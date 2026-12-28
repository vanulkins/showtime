"""Read the Telegram iOS regular phone profile from Git. No external UI references."""
import argparse
import json
from pathlib import Path
import math
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

from media_io import save_json, sha256
import source_art

BASE = "submodules/TelegramUI/"
PEER = BASE + "Components/PeerInfo/"
HEADER = PEER + "PeerInfoScreen/Sources/PeerInfoHeaderNode.swift"
BUTTON = PEER + "PeerInfoScreen/Sources/PeerInfoHeaderButtonNode.swift"
LIST = PEER + "PeerInfoVisualMediaPaneNode/Sources/GiftsListView.swift"
GRID = PEER + "PeerInfoPaneNode/Sources/PeerInfoGiftsGridLayout.swift"
ITEM = BASE + "Components/Gifts/GiftItemComponent/Sources/GiftItemComponent.swift"
PREFS = "submodules/TelegramUIPreferences/Sources/ExperimentalUISettings.swift"
ROUTE = BASE + "Sources/SharedAccountContext.swift"
THEME = "submodules/TelegramPresentationData/Sources/DefaultDayPresentationTheme.swift"
STRINGS = "Telegram/Telegram-iOS/en.lproj/Localizable.strings"
REPO = "https://github.com/TelegramMessenger/Telegram-iOS"
N = r"([0-9]+(?:\.[0-9]+)?)"


def find(text, pattern):
    m = re.search(pattern, text)
    if not m:
        raise ValueError(f"Telegram route changed. Inspect the pinned code and update the port for {pattern}")
    return m.group(1)


def metrics(repo, width, side=0):
    """Portrait iPhone, ordinary user, default profile, 3 or more gifts."""
    if not 0 < width <= 480 or not 0 <= side < width / 4:
        raise ValueError("This adapter targets the regular portrait phone pane")
    prefs, route, header, button, listing, grid, item, theme = [
        repo.read(p) for p in (PREFS, ROUTE, HEADER, BUTTON, LIST, GRID, ITEM, THEME)]
    if ("profileV2: false" not in prefs or "profileScreenRoute(context: context, peer: peer)" not in route
            or "case .today:" not in route or "peerInfoControllerImpl(" not in route
            or "style: .glass" not in listing or "itemFrame.origin.y += starsOptionSize.height + optionSpacing" not in listing
            or 'ribbonText = "#\\(gift.number)"' not in listing):
        raise ValueError("Recheck Telegram user routing and GiftsListView at this commit")
    columns = int(find(grid, r'else\s*\{\s*return (\d+)\s*\}\s*\}\s*$'))
    inset = side + float(find(listing, r"itemsSideInset = params.sideInset \+ " + N))
    gap = float(find(listing, r"optionSpacing: CGFloat = " + N))
    cell = (width - 2*inset - gap*(columns-1)) / columns
    profile = item.split("case .profile, .select:")[-1].split("case .thumbnail:")[0]
    ratio = find(profile, r"floor\(([\d.]+ \* availableSize.height / [\d.]+)\)").split()
    return dict(width=width, avatar=float(find(header, r"avatarSize: CGFloat = presentedInFormSheet \? [\d.]+ : "+N)),
                buttonHeight=float(find(header, r"buttonSize = CGSize\(width: buttonWidth, height: "+N)),
                buttonSpacing=float(find(header, r"buttonSpacing: CGFloat = "+N)),
                buttonInset=float(find(header, r"buttonSideInset = max\("+N)),
                radius=float(find(button, r"cornerRadius: min\("+N)),
                iconBox=float(find(button, r"let iconSize = CGSize\(width: "+N)),
                label=float(find(button, r"text.lowercased\(\), font: Font.regular\("+N)),
                labelBottom=float(find(button, r"size.height - titleSize.height - "+N)),
                accent="#"+find(theme, r"defaultDayAccentColor = UIColor\(rgb: 0x(\w{6})"),
                background="#"+find(theme, r"blocksBackgroundColor: UIColor\(rgb: 0x(\w{6})"),
                card="#"+find(theme, r"itemBlocksBackgroundColor: UIColor\(rgb: 0x(\w{6})"),
                grid=dict(inset=inset, columns=columns, gap=gap, cell=cell,
                          icon=math.floor(float(ratio[0])*cell/float(ratio[4])),
                          radius=float(find(profile, r"case .glass:\s*cornerRadius = "+N)),
                          uniqueRibbon="#<gift.number>", saleRibbon="PeerInfo.Gifts.Sale"))


def action_spec(repo, key):
    button = repo.read(BUTTON)
    header = repo.read(HEADER)
    if not re.fullmatch(r"message|call|videoCall|mute|unmute|more|search|addMember|stop|leave", key):
        raise ValueError("Use a supported action in the active PeerInfoHeaderNode branch")
    term = find(header, r"buttonText = presentationData.strings.(PeerInfo_\w+)\s+buttonIcon = \."+key+r"\b")
    label = find(repo.read(STRINGS), r'"'+re.escape(term.replace("_", "."))+r'"\s*=\s*"([^"]+)"')
    animation = re.search(r'case \.'+key+r':\s*animationName = "([^"]+)"', button)
    if animation:
        path = BASE + "Resources/Animations/" + animation[1] + ".json"
        frame = "last" if key in ("mute", "unmute") else 0
    else:
        name = find(button, r'case \.'+key+r':\s*imageName = "([^"]+)"')
        directory = BASE + "Images.xcassets/" + name + ".imageset/"
        images = json.loads(repo.read(directory + "Contents.json"))["images"]
        path = directory + next(i["filename"] for i in images if "filename" in i)
        frame = 0
    return dict(key=key, text=label.lower(), asset=path, frame=frame)


def actions(repo, part, scale):
    if part["source"] != HEADER or "buttonWidth" not in part["match"]:
        raise ValueError("Bind the action row to PeerInfoHeaderNode.buttonWidth")
    width = part["width"]
    m = metrics(repo, width)
    keys = part["keys"]
    if not keys or len(keys) != len(set(keys)):
        raise ValueError("Choose distinct actions for this viewer")
    gap, inset = m["buttonSpacing"], max(m["buttonInset"], part.get("containerInset", 0))
    w = (width - 2*inset + gap) / len(keys) - gap
    px = lambda pt: round(pt * scale)
    h = px(m["buttonHeight"])
    layer = Image.new("RGBA", (px(width), h))
    for index, key in enumerate(keys):
        spec = action_spec(repo, key)
        x = px(inset + index*(w+gap))
        cell = Image.new("RGBA", (px(w), h))
        ImageDraw.Draw(cell).rounded_rectangle((0, 0, cell.width-1, h-1), px(m["radius"]), fill=m["card"])
        path = spec["asset"]
        data = source_art.blob(repo, path)
        box = px(m["iconBox"])
        if path.endswith(".pdf"):
            import pypdfium2 as pdf
            with pdf.PdfDocument(data) as doc:
                dims = tuple(px(v) for v in doc[0].get_size())
        else:
            dims = (box, box)
        icon = source_art.decode(data, Path(path).suffix, dims, spec["frame"], m["accent"])
        cell.alpha_composite(icon, ((cell.width-icon.width)//2, px(1)+(box-icon.height)//2))
        font = ImageFont.truetype(str(source_art.FONT), px(m["label"]))
        font.set_variation_by_name("Regular")
        ImageDraw.Draw(cell).text((cell.width//2, h-px(m["labelBottom"])-font.getmetrics()[1]),
                                  spec["text"], anchor="ms", font=font, fill=m["accent"])
        layer.alpha_composite(cell, (x, 0))
    return layer


def gift_tile(repo, gift, m, scale, ribbon):
    """Unlisted unique gifts. Runtime model and pattern come from the collectible."""
    import colorsys
    from PIL import ImageColor, ImageOps

    number = gift["number"]
    if (type(number) is not int or number < 1 or
            not re.fullmatch(r"https://t\.me/nft/[A-Za-z0-9]+-" + str(number), gift["url"])):
        raise ValueError("Use the matching public collectible id and number")
    for key in ("model", "pattern"):
        if sha256(Path(gift[key])) != gift.get(key + "_sha256"):
            raise ValueError(f"Changed {key}. Use original telegram_media.py outputs")
    model = Path(gift["model"])
    if model.suffix.lower() not in (".tgs", ".json"):
        raise ValueError("Use original vector gift media, never cropped grid tiles")
    cell, icon = round(m["cell"]*scale), round(m["icon"]*scale)
    art = source_art.decode(model.read_bytes(), model.suffix.lower(), (icon, icon), gift.get("frame", 0))
    grad = Image.radial_gradient("L").resize((cell, cell))
    tile = ImageOps.colorize(grad, gift["inner"], gift["outer"]).convert("RGBA")
    # Approximation of the cover pattern distribution. Keep it separate from model art.
    with Image.open(gift["pattern"]) as pat:
        if pat.mode != "RGBA" or pat.getextrema()[3][0] != 0:
            raise ValueError("Supply the collectible's transparent pattern mask")
        alpha = pat.getchannel("A")
    for n in range(12):
        angle = n*math.pi/6
        size = round(cell*(.095 if n % 2 else .12))
        symbol = Image.new("RGBA", (size, size), gift["patternColor"])
        symbol.putalpha(alpha.resize(symbol.size).point(lambda v: v*.18))
        tile.alpha_composite(symbol, (round((cell-size)/2+cell*.41*math.cos(angle)),
                                      round((cell-size)/2+cell*.41*math.sin(angle))))
    tile.alpha_composite(art, ((cell-icon)//2, (cell-icon)//2))
    mask = Image.new("L", tile.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, cell-1, cell-1), round(scale*m["radius"]), fill=255)
    tile.putalpha(mask)
    h, s, v = colorsys.rgb_to_hsv(*(i/255 for i in ImageColor.getrgb(gift["outer"])))

    def color(a, b, c):
        return tuple(round(t*255) for t in colorsys.hsv_to_rgb(h*a, min(1, s*b), min(1, v*c)))

    stripe = ImageOps.colorize(Image.linear_gradient("L").rotate(-45, expand=True).resize(ribbon.size),
                              color(.97, 1.45, .89), color(1.01, 1.22, 1.04)).convert("RGBA")
    stripe.putalpha(ribbon.getchannel("A"))
    tile.alpha_composite(stripe, (cell-stripe.width+2*scale, -2*scale))
    label = source_art.text_layer(f"#{number}", 10*scale, "white", "SemiBold")
    label = label.rotate(-45, Image.Resampling.BICUBIC, expand=True)
    tile.alpha_composite(label, (cell-20*scale-label.width//2, 20*scale-label.height//2))
    return tile


def grid(repo, part, scale):
    import pypdfium2 as pdf
    if part["source"] != LIST or "optionSpacing" not in part["match"]:
        raise ValueError("Bind the gift grid to GiftsListView.optionSpacing")
    width, gifts = part["width"], part["gifts"]
    m = metrics(repo, width, part.get("sideInset", 0))["grid"]
    cols, step = m["columns"], m["cell"]+m["gap"]
    if len(gifts) < cols or len(gifts) != len({g["url"] for g in gifts}):
        raise ValueError("Use at least one full row of distinct, unlisted collectible models")
    dims = source_art.dimensions([width*scale, round((math.ceil(len(gifts)/cols)*step-m["gap"])*scale)])
    layer = Image.new("RGBA", dims)
    path = BASE + "Images.xcassets/Premium/GiftRibbon.imageset/giftline_cell.pdf"
    data = source_art.blob(repo, path)
    with pdf.PdfDocument(data) as doc:
        ribbon_size = tuple(round(v*scale) for v in doc[0].get_size())
    ribbon = source_art.decode(data, ".pdf", ribbon_size)
    for index, gift in enumerate(gifts):
        row, col = divmod(index, cols)
        tile = gift_tile(repo, gift, m, scale, ribbon)
        layer.alpha_composite(tile, (round((m["inset"]+col*step)*scale), round(row*step*scale)))
    return layer


def main():
    from repo_ui import Checkout, git
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--revision")
    p.add_argument("--width", type=int, default=402)
    p.add_argument("--keys", nargs="+", required=True)
    p.add_argument("--profile-style", choices=["classic"], required=True,
                   help="Explicit classic component probe only. Use telegram_profile.py for a full v2 profile.")
    args = p.parse_args()
    rev = args.revision or git(args.checkout, "rev-parse", "HEAD").strip()
    repo = Checkout(args.checkout, REPO, rev)
    m = metrics(repo, args.width)
    row = dict(kind="telegram-actions", source=HEADER, match="let buttonWidth = (width - stripLeft",
               use="regular phone header, no custom peer color", width=args.width, keys=args.keys)
    repo.evidence(row)
    result = actions(repo, row, 3)
    args.out.mkdir(parents=True, exist_ok=False)
    result.save(args.out / "actions@3x.png")
    save_json(args.out / "profile.json", dict(revision=repo.revision, metrics=m, row=row,
                                              icons=[action_spec(repo, k) for k in args.keys]))
    print(args.out / "profile.json")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, ImportError, subprocess.SubprocessError) as e:
        sys.exit(f"Telegram UI: {e}")
