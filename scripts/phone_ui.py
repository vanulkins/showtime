"""Small point-based drawing helpers for editable app prototypes. No system font lookup."""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

INTER = Path(__file__).resolve().parents[1] / "assets/inter/Inter.ttf"


@lru_cache(maxsize=48)
def font(path, pixels, optical, weight):
    face = ImageFont.truetype(str(path), pixels)
    if path == INTER:
        face.set_variation_by_axes([optical, weight])
    return face


class View:
    def __init__(self, width, height, fill=None, scale=3, typeface=INTER):
        self.s = scale
        self.face = typeface
        self.image = Image.new("RGBA", (width*scale, height*scale), fill)
        self.draw = ImageDraw.Draw(self.image)

    def xy(self, *values):
        return tuple(round(v*self.s) for v in values)

    def box(self, x, y, w, h, r, color, line=None, size=1):
        self.draw.rounded_rectangle(self.xy(x, y, x+w, y+h), round(r*self.s),
                                    fill=color, outline=line, width=round(size*self.s))

    def text(self, x, y, string, size, weight=450, color="#121c21", anchor="lm"):
        face = font(self.face, round(size*self.s), max(14, min(32, round(size))), weight)
        self.draw.text(self.xy(x, y), string, font=face, fill=color, anchor=anchor)

    def line(self, points, color, width=2):
        pts = [self.xy(*p) for p in points]
        self.draw.line(pts, fill=color, width=round(width*self.s), joint="curve")
        for x,y in points:
            self.box(x-width/2, y-width/2, width, width, width/2, color)

    def glass(self, x, y, w, h, r, blur=14, tint=(255,255,255,155)):
        # Call on a populated surface to sample its actual backdrop.
        area = self.xy(x, y, x+w, y+h)
        behind = self.image.filter(ImageFilter.GaussianBlur(blur*self.s)).crop(area)
        tile = Image.alpha_composite(behind, Image.new("RGBA", behind.size, tint))
        mask = Image.new("L", tile.size)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,tile.width-1,tile.height-1), r*self.s, 255)
        self.image.paste(tile, area, mask)
        self.box(x, y, w, h, r, None, "#ffffff", .67)

    def status(self, time="9:41", color="#090b0d"):
        # 402-point canvas. Showtime's bezel already includes the island.
        self.text(70, 32, time, 17, 650, color, "mm")
        for i in range(4):
            self.box(281+4.5*i, 35-i*2.35, 3.2, 4+i*2.35, 1, color)
        for radius in (4.4, 8.3, 12.2):
            self.draw.arc(self.xy(312-radius,40-radius,312+radius,40+radius),
                          226,314,fill=color,width=round(2.6*self.s))
        self.box(310.8,37.2,2.4,2.4,1.2,color)
        self.box(326,27,24,12,3.8,None,"#868888",1)
        self.box(328,29,20,8,2,color)
        self.box(351,31,1,4,0.5,"#868888")

    def save(self, path):
        self.image.save(path, compress_level=4)
