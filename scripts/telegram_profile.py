"""Reconstruct the Telegram iOS Profile v2 user/Gifts fixture from a pinned Git tree."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from media_io import save_json, sha256
from phone_ui import View, font
from repo_ui import Checkout, git
import source_art
from telegram_ui import BASE, PEER, LIST, REPO, STRINGS, THEME, N, find, PREFS, ROUTE
from ui_sources import register

MODEL = PEER + "ProfileModel/Sources/"
VIEW = PEER + "ProfileScreen/Sources/"
LAYOUT = MODEL + "ProfileHeaderLayout.swift"
BUTTONS = VIEW + "ProfileActionButtonsView.swift"
CARD = VIEW + "ProfileInfoCardView.swift"
PANE = PEER + "PeerInfoPanes/Sources/PeerInfoPaneContainerNode.swift"
ROUTING = PEER + "PeerInfoPaneNode/Sources/ProfileV2Routing.swift"
AVATAR = "submodules/AvatarPlaceholderColors/Sources/AvatarPlaceholderColors.swift"
TABS = BASE + "Components/HorizontalTabsComponent/Sources/HorizontalTabsComponent.swift"
ACTIONS = ("message", "call", "videoCall", "mute", "more")
WIDTH, HEIGHT = 402, 874


def constants(source):
    return {k: float(v) for k, v in re.findall(r"static let (\w+): CGFloat = " + N, source)}


def geometry(m, count, card_height, row=86, width=WIDTH):
    """ProfileHeaderLayout: one name line, no music, no level, one card."""
    size = m["buttonSize"]
    inset = m["cardHorizontalInset"]
    gap = m[{3: "buttonGapThree", 4: "buttonGapFour", 5: "buttonGapFive"}[count]]
    gap = min(gap, max(0, (width - 2*inset - count*size)/(count-1)))
    start = (width - count*size - (count-1)*gap)/2
    top = row + m["statusCenterOffset"] + m["buttonsBelowStatus"]
    avatar = m["avatarSize"]
    card_y = top + m["cardBelowButtonsTop"]
    return dict(avatar=[(width-avatar)/2, row + m["avatarCenterOffset"] - avatar/2, avatar],
                nameY=row + m["nameCenterOffset"], statusY=row + m["statusCenterOffset"],
                buttons=[[start+i*(size+gap), top, size] for i in range(count)],
                labelY=top + size + m["buttonLabelGap"] + m["buttonLabelHeight"]/2,
                card=[inset, card_y, width-2*inset, card_height],
                bottom=card_y + card_height + m["contentBottomSpacing"])


def string(repo, key):
    return find(repo.read(STRINGS), r'"' + re.escape(key) + r'"\s*=\s*"([^"]+)"')


def catalog(repo, name):
    directory = BASE + "Images.xcassets/" + name + ".imageset/"
    images = json.loads(repo.read(directory + "Contents.json"))["images"]
    return directory + next(i["filename"] for i in images if i.get("filename", "").endswith(".pdf"))


def action(repo, key):
    text = re.sub(r"//.*", "", repo.read(BUTTONS))
    if key == "mute":
        title = find(text, r'PeerInfo_ButtonUnmute : strings\.(PeerInfo_ButtonMute)')
        anim = find(text, r'isMuted \? "anim_profilemute" : "(\w+)"')
    else:
        title = find(text, r'case \.' + key + r':\s*return strings\.(PeerInfo_\w+)')
        if key == "more":
            anim = find(text, r'case \.more:\s*imageName = nil\s*animationName = "(\w+)"')
        else:
            name = find(text, r'case \.' + key + r'(?:, \.discussion)?:\s*imageName = "([^"]+)"')
            return [catalog(repo, name), string(repo, title.replace("_", ".")).lower()]
    return [BASE + "Resources/Animations/" + anim + ".json", string(repo, title.replace("_", ".")).lower()]


def check_contact(repo):
    """This fixture is a saved contact. A stranger has extra action rows before the panes."""
    content = repo.read(MODEL + "ProfileContent.swift")
    rows = re.findall(r"infoRows.append\(\.(username|birthday|bio)\(", content)
    if (rows != ["username", "birthday", "bio"] or
            "!s.isMyProfile && !s.isContact && !s.isBot" not in content or
            "return isContact ?? true" not in repo.read(MODEL + "ProfileEdit.swift")):
        raise ValueError("Recheck the contact card, action sections and Edit visibility")


def inspect(repo):
    check_contact(repo)
    checks = {
        ROUTE: ["profileScreenRoute(context: context, peer: peer)"],
        PREFS: ["profileV2: false"],
        ROUTING: ["(debugFlag || botHasProfileWidget) && !ProfileV2Killswitch.isActive"],
        VIEW + "ProfileSnapshotAdapter.swift": ["peerInfoHeaderButtons(", "buttons.append(.mute(isMuted: isMuted))"],
        PEER + "PeerInfoData/Sources/PeerInfoData.swift": ["result.append(." + k + ")" for k in ACTIONS],
        VIEW + "PageCore/ProfilePageCore+Layout.swift": ["itemPrimaryTextColor"],
        BUTTONS: ["startingPosition: plays ? .begin : .end", ".lowercased()"],
        VIEW + "ProfileBarKeys.swift": ["edit: strings.Common_Edit"],
        VIEW + "ProfileScreenComponent.swift": ["y: contentBottom", "icon = .qrCode", "strings.Profile_Username"],
        PEER + "PeerInfoPaneNode/Sources/PeerInfoNavigationButtons.swift": ["flags.canEdit", "normal.right.append(.edit)"],
        CARD: ['"Settings/QrIcon"', 'Font.regular(15.0)', 'Font.regular(17.0)'],
        TABS: ["Font.medium(15.0)", "let sideInset: CGFloat = 16.0"],
        PANE: ["layout: .fit", "currentState?.gifts.prefix(3)", "let iconSize = CGSize(width: 18.0", "10.0 + tabsHeight + 10.0 + 6.0"],
    }
    for path, terms in checks.items():
        for term in terms:
            if term not in repo.read(path):
                raise ValueError(f"Recheck {path} at {repo.revision}: {term}")
    theme = repo.read(THEME)
    m = dict(accent="#"+find(theme, r"defaultDayAccentColor = UIColor\(rgb: 0x(\w{6})"),
             background="#"+find(theme, r"blocksBackgroundColor: UIColor\(rgb: 0x(\w{6})"),
             card="#"+find(theme, r"itemBlocksBackgroundColor: UIColor\(rgb: 0x(\w{6})"))
    c = constants(repo.read(CARD))
    layout = geometry(constants(repo.read(LAYOUT)), len(ACTIONS), 3*c["oneLineRowHeight"])
    tabs = float(find(repo.read(PANE), r"let tabsHeight: CGFloat = " + N))
    colors = ["#" + find(repo.read(THEME), key + r": UIColor\(rgb: 0x(\w{6})")
              for key in ("itemPrimaryTextColor", "itemSecondaryTextColor", "itemBlocksSeparatorColor")]
    pairs = re.findall(r"\[UIColor\(rgb: 0x(\w{6})\), UIColor\(rgb: 0x(\w{6})\)\]", repo.read(AVATAR))
    return dict(layout=layout, gridY=round(layout["bottom"]+26+tabs), tabs=tabs, rows=c,
                colors=colors, gradient=pairs[2], background=m["background"], white=m["card"],
                accent=m["accent"], icons=[action(repo, key) for key in ACTIONS],
                qr=catalog(repo, "Settings/QrIcon"), back=catalog(repo, "Navigation/Back"),
                title=float(find(repo.read(VIEW + "ProfileHeaderView.swift"), r"Font.semibold\(" + N)),
                label=float(find(repo.read(BUTTONS), r"Font.regular\(" + N)),
                iconBox=float(find(repo.read(BUTTONS), r"iconBoxSize = CGSize\(width: " + N)))


def header(repo, part, scale):
    if (part["source"] != LAYOUT or "profileHeaderLayout(" not in part["match"]
            or part["width"] != WIDTH or len(part["gifts"]) < 3):
        raise ValueError("Use the 402pt Profile v2 fixture with at least three collectibles")
    import pypdfium2 as pdf
    m = inspect(repo)
    g = m["layout"]
    ink, gray, separator = m["colors"]
    v = View(WIDTH, m["gridY"], m["background"], scale)
    v.status()

    def label(x, y, text, pt, color=ink, weight=400, anchor="ms"):
        v.text(x, y + .34*pt, text, pt, weight, color, anchor)

    def glass(x, y, w, h):
        # Uniform day background. UIKit's material and specular response are approximated.
        pad = 24 * scale
        width, height = v.xy(w, h)
        mask = Image.new("L", (width+2*pad, height+2*pad))
        ImageDraw.Draw(mask).rounded_rectangle((pad, pad, pad+width-1, pad+height-1), height//2, 22)
        shade = Image.new("RGBA", mask.size, "#48485d")
        shade.putalpha(mask.filter(ImageFilter.GaussianBlur(8*scale)))
        v.image.alpha_composite(shade, v.xy(x-24, y-22))
        v.box(x, y, w, h, h/2, m["white"])

    def icon(path, x, y, color=ink):
        data = source_art.blob(repo, path)
        if path.endswith(".pdf"):
            with pdf.PdfDocument(data) as doc:
                dims = v.xy(*doc[0].get_size())
        else:
            dims = v.xy(m["iconBox"], m["iconBox"])
        im = source_art.decode(data, Path(path).suffix, dims, "last", color)
        cx, cy = v.xy(x, y)
        v.image.alpha_composite(im, (cx-im.width//2, cy-im.height//2))

    glass(16, 64, 44, 44)
    icon(m["back"], 38, 86)
    edit = string(repo, "Common.Edit")
    edit_width = round(font(v.face, 17*scale, 17, 500).getlength(edit)/scale) + 24
    glass(WIDTH-16-edit_width, 64, edit_width, 44)
    label(WIDTH-16-edit_width/2, 86, edit, 17, weight=500)
    x, y, d = g["avatar"]
    size = v.xy(d, d)
    gradient = Image.linear_gradient("L").resize(size)
    bottom, top = m["gradient"]
    avatar = ImageOps.colorize(gradient, "#"+top, "#"+bottom)
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).ellipse((0, 0, size[0]-1, size[1]-1), fill=255)
    v.image.paste(avatar, v.xy(x, y), mask)
    label(WIDTH/2, y+d/2, "AR", 51, m["white"], 600)
    label(WIDTH/2, g["nameY"], "Alex River", m["title"], weight=600)
    label(WIDTH/2, g["statusY"], string(repo, "Presence.online"), 17, gray)
    for (x, y, d), (path, title) in zip(g["buttons"], m["icons"]):
        glass(x, y, d, d)
        icon(path, x+d/2, y+d/2)
        label(x+d/2, g["labelY"], title, m["label"])

    c = m["rows"]
    x, y, w, h = g["card"]
    v.box(x, y, w, h, c["cornerRadius"], m["white"])
    inset = c["horizontalInset"]
    rows = (("Profile.Username", "@alexriver", m["accent"]), ("UserInfo.Birthday", "21 October", ink),
            ("Profile.About", "Collecting tiny works of art.", ink))
    for i, (key, text, color) in enumerate(rows):
        ry = y + i*c["oneLineRowHeight"]
        if i:
            v.draw.line(v.xy(x+inset, ry, x+w-inset, ry), fill=separator, width=round(c["separatorHeight"]*scale))
        label(x+inset, ry+c["topPadding"]+c["labelLineHeight"]/2, string(repo, key), 15, gray, anchor="ls")
        label(x+inset, ry+c["topPadding"]+c["labelLineHeight"]+c["labelValueSpacing"]+
              c["valueLineHeight"]/2, text, 17, color, anchor="ls")
    icon(m["qr"], x+w-c["qrTrailingInset"]-c["qrSize"]/2, y+c["qrTop"]+c["qrSize"]/2, m["accent"])

    titles = [string(repo, "PeerInfo.Pane"+key) for key in ("Gifts", "Media", "Links")]
    widths = [font(v.face, 15*scale, 15, 500).getlength(s)/scale+32 for s in titles]
    widths[0] += 2+3*18+2
    x, y, h = (WIDTH-sum(widths))/2, g["bottom"]+10, m["tabs"]
    lens = float(find(repo.read(TABS), r"let lensInset: CGFloat = " + N))
    glass(x-lens, y, sum(widths)+2*lens, h)
    v.box(x, y+lens, widths[0], h-2*lens, (h-2*lens)/2, m["background"])
    for i, (title, width) in enumerate(zip(titles, widths)):
        label(x+16, y+h/2, title, 15, ink, 500, "ls")
        if i == 0:
            for j, gift in enumerate(part["gifts"][:3]):
                model = Path(gift["model"])
                if model.suffix != ".tgs" or sha256(model) != gift.get("model_sha256"):
                    raise ValueError("Use original .tgs files for Gifts tab previews")
                art = source_art.decode(model.read_bytes(), model.suffix, v.xy(18, 18))
                v.image.alpha_composite(art, v.xy(x+width-16-56+19*j, y+h/2-9))
        x += width
    return v.image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("media", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--profile-style", choices=["v2"], required=True,
                        help="Explicit experimental fixture. Inspect ProfileV2Routing for the actual route.")
    parser.add_argument("--exchange", action="store_true", help="Preview the proposed extra menu action")
    parser.add_argument("--gift", type=int, choices=range(1,7), help="Also register a visible gift and its stock menu, 1-based")
    args = parser.parse_args()
    if args.exchange and not args.gift:
        parser.error("--exchange needs --gift")
    rev = args.revision
    if not rev and not (args.checkout/".git").exists():
        parser.error("Pass --revision with the verified commit for extracted Telegram archives")
    if not rev:
        # Never silently reuse an old worktree. Fetch the tip without switching the user's branch.
        Checkout(args.checkout, REPO, git(args.checkout, "rev-parse", "HEAD").strip())
        shallow = git(args.checkout, "rev-parse", "--is-shallow-repository").strip() == "true"
        git(args.checkout, "fetch", *(["--depth=1"] if shallow else []), "origin", "HEAD")
        rev = git(args.checkout, "rev-parse", "FETCH_HEAD").strip()
    repo = Checkout(args.checkout, REPO, rev)
    gifts = json.loads(args.media.read_text())
    if len(gifts) < 6:
        raise ValueError("Provide six distinct original models for the two visible rows")
    gifts = gifts[:6]
    for gift in gifts:
        for key in ("model", "pattern"):
            gift[key] = str((args.media.parent/gift[key]).resolve())
    m = inspect(repo)
    parts = [
        dict(kind="telegram-v2-header", at=[0, 0], width=WIDTH, gifts=gifts, source=LAYOUT,
             match="public func profileHeaderLayout(", use="Profile v2 enabled, outside chat, calls enabled"),
        dict(kind="telegram-grid", at=[0, 3*m["gridY"]], width=WIDTH, gifts=gifts, source=LIST,
             match="let optionSpacing: CGFloat = 10.0", use="Visible unlisted collectibles in the Gifts pane")]
    screen = dict(name="profile", origin="repository", parts=parts, size=[WIDTH*3, HEIGHT*3],
                  scale=3, background=m["background"])
    identity = dict(app="Telegram iOS", revision=repo.revision, repository=REPO)
    screens = [screen]
    if args.gift:
        from telegram_gift import states
        screens.extend(states(repo, screen, args.gift-1))
    register(args.out, **identity, screens=screens, checkout=args.checkout)
    save_json(args.out/"intake.json", dict(**identity, screens=screens, checkout=str(args.checkout.resolve())))
    save_json(args.out/"profile-layout.json", dict(**identity, metrics=m, route=ROUTING,
              variant="Profile v2 explicitly enabled, day theme, fictional contact outside chat, no phone, stories or collections, voice and video enabled",
              approximations=["Inter", "glass", "material shadows", "status bar", "navigation", "tab lens", "gift pattern and gradient"],
              blobs={key: val[0] for key, val in repo.blobs.items()}))
    reference = "ui-sources/profile.png"
    ui = dict(**identity, mode="existing", screens=[dict(name="profile", frame=0, origin="repository",
              reference=reference, preserve=[[16, 270, 370, 90], [16, 604, 370, 208]],
              changes="Unmodified Profile v2 baseline with sample content")])
    layers = [dict(image=reference, keys=[[0,0,0,WIDTH,HEIGHT,1,0]])]
    for i, state in enumerate(screens[1:], 1):
        ref = "ui-sources/"+state["name"]+".png"
        ui["screens"].append(dict(name=state["name"], frame=i*60, origin="repository", reference=ref,
                              preserve=[[18,320,365,160],[16,554,370,198]], changes="Stock UI review"))
        layers.append(dict(image=ref, start=i*60, keys=[[0,0,0,WIDTH,HEIGHT,1,0]]))
    if args.exchange:
        from telegram_gift import menu, menu_layout
        x, y = [v/3 for v in screens[-1]["parts"][-1]["at"]]
        base = menu(repo,3)
        feature = menu(repo,3,"Offer a Trade")
        feature.save(args.out/"trade.png")
        m = menu_layout(repo)
        start = base.height/3-m["radius"]
        # The fourth row only extends the lower rounded edge of the original menu.
        layers.append(dict(image="trade.png",start=120,keys=[[0,x,y,feature.width/3,feature.height/3,1,0]]))
        ui["screens"][-1].update(changes="Append the proposed trade row, preserving all three existing actions",
             preserve=[[x+8,y+8,m["width"]-16,base.height/3-16],[16,580,370,172]],
             edits=[[x,y+start,m["width"],feature.height/3-start]])
    save_json(args.out/"scene.json", dict(version=1, viewport=[WIDTH,HEIGHT], frames=len(screens)*60, scale=3,
              layout="full", palette="sage", device="iphone-17-pro-silver", events=[], ui=ui,layers=layers))
    print(args.out/"scene.json")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, ImportError, subprocess.SubprocessError) as error:
        sys.exit(f"Telegram Profile v2: {error}")
