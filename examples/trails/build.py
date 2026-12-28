"""Generate an original, editable phone demo entirely on CPU. No downloaded photos."""
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"scripts"))
from phone_ui import View

INK, GRAY, GREEN, PAPER = "#122527", "#647474", "#00806a", "#f7f8f6"


def landscape(seed, path):
    rng = random.Random(seed+172)
    palette = [
        ["#91c7eb","#ffe0a2","#fb9c63","#c96b61","#824059","#403351","#172241"],
        ["#a0d4f7","#fff6d6","#99c5c6","#53959f","#296679","#13495c","#0b3041"],
        ["#c2bee7","#ffdcc8","#df95a0","#ad658c","#693b78","#3b3060","#212344"]
    ][seed]
    w,h = 1206, 846
    palette_rgb = np.array([ImageColor.getrgb(c) for c in palette], dtype=np.float32)
    y,x = np.ogrid[:h,:w]
    sx, sy = [838,394,583][seed], 204
    blend = np.minimum(1,y[:,:,None]/480)
    glow = np.exp(-((x-sx)**2+(y-sy)**2)/94000)[:,:,None]
    sky = (1-blend)*palette_rgb[0]+blend*palette_rgb[1]
    result = sky*(1-glow)+glow*[255,225,164]
    lake = 552
    t = np.linspace(0,1,h-lake)[:,None,None]
    result[lake:] = (1-t)*palette_rgb[1]+t*palette_rgb[4]
    im = Image.fromarray(result.astype("uint8"))
    d = ImageDraw.Draw(im, "RGBA")
    d.ellipse((sx-82,sy-82,sx+82,sy+82), "#fff6ce")
    for j in range(4):
        ridge = []
        rough = 0
        for i in range(w):
            rough = rough*.92 + rng.uniform(-3.2,3.2)
            offset = seed*8+j*4
            height = 328+j*76+76*math.sin(i/161+offset)+32*math.sin(i/69+offset*2)+11*math.sin(i/23)+rough
            ridge.append((i,min(lake,height)))
        d.polygon([(0,lake)]+ridge+[(w,lake)], palette[j+2])
        for i,v in ridge[::3]:
            d.line((i,lake,i,lake+(lake-v)*.6), (*ImageColor.getrgb(palette[j+2]),69),3)
    for _ in range(1750):
        i,v = rng.randrange(w),rng.randrange(lake,h)
        bright = abs(i-sx)<(v-lake)*.4+13
        d.line((i,v,i+rng.randrange(4,58),v), (255,240,181,160) if bright else
               (*ImageColor.getrgb(palette[4]),rng.randrange(10,85)), rng.randrange(1,5))
    for j in range(2):
        extent = 570 if j == seed else 365
        for i in range(0,extent,3):
            u = i if j == 0 else w-i
            fall = (1-i/extent)**1.25
            v = h-123*fall+12*math.sin(i/43)
            length = (62+rng.random()*339)*fall+rng.random()*50
            d.line((u,v-length,u,h),palette[6],4)
            for k in range(11):
                yy = v-length+length*k/13
                width = length*(.014+k*.007)
                d.polygon([(u,yy),(u-width,yy+length/4),(u+width,yy+length/4)],palette[6])
    noise = np.random.default_rng(seed).normal(0,2.6,(h,w,1))
    Image.fromarray(np.clip(np.asarray(im)+noise,0,255).astype("uint8")).save(path)


def build(out):
    out.mkdir(parents=True, exist_ok=False)
    for i in range(2):
        landscape(i, out/f"lake{i}.png")
    v = View(402,874,PAPER)
    v.text(20,95,"Explore",36,760,INK)
    v.box(337,70,46,46,23,"white","#e6e9e9")
    for i in range(3):
        y = 87+i*6
        v.line([(351,y),(369,y)],INK,1.6)
        v.box([354,362,356][i],y-2,4,4,2,INK)
    v.box(18,134,366,36,18,"#e8eae9")
    v.box(20,136,121,32,16,"white")
    for i,name in enumerate(["Nearby","Popular","Saved"]):
        v.text(80+121*i,152,name,14,610 if i==0 else 510,INK,"mm")
    for i,(name,meta,rating) in enumerate([
        ("Emerald Bay","Moderate   ·   7.2 km   ·   2 h 15","4.9"),
        ("Mirror Lake","Easy   ·   3.8 km   ·   1 h 05","4.8")]):
        y = 192+328*i
        v.text(21,y+255,name,22,710,INK)
        v.text(382,y+255,rating,16,650,INK,"rm")
        v.text(22,y+283,meta,15,470,GRAY)
        points = [(342+math.sin(j*math.pi/5)*r, y+255-math.cos(j*math.pi/5)*r)
                  for j,r in enumerate([8.4,4.2]*5)]
        v.draw.polygon([v.xy(*p) for p in points],fill="#f79724")
    v.save(out/"list.png")
    v = View(402,592,PAPER)
    v.text(22,39,"LAKE TAHOE    /    CALIFORNIA",13,730,GREEN)
    v.text(20,80,"Emerald Bay",36,750,INK)
    v.text(22,124,"Moderate   ·   Out and back",16,510,GRAY)
    v.box(18,158,366,96,23,"#e3eeea")
    for i,(key,value) in enumerate([("Distance","7.2 km"),("Elevation","340 m"),("Duration","2 h 15")]):
        v.text(37+117*i,188,key,14,510,GRAY)
        v.text(37+117*i,218,value,21,700,INK)
    v.text(22,296,"About the trail",22,690,INK)
    for i,line in enumerate(["Follow the shore through quiet pine groves","to a granite lookout over the bay. Go early","for still water and soft light."]):
        v.text(22,335+i*24,line,16,440,GRAY)
    v.box(20,493,362,57,29,GREEN)
    v.text(201,521,"Start trail",18,640,"white","mm")
    v.save(out/"details.png")
    v = View(402,130)
    for x in (18,338):
        v.box(x,66,46,46,23,"#ffffffcc","#ffffff",.7)
    v.line([(44,81),(36,89),(44,97)],INK,2.6)
    for x in (354,361,368):
        v.box(x-1.6,87.4,3.2,3.2,1.6,INK)
    v.save(out/"nav.png")
    v = View(402,65)
    v.status()
    v.save(out/"status.png")
    # Progressive press, shared landscape, separate labels and navigation.
    def layer(image, keys):
        return {"image":image+".png","keys":keys}
    layers = [
        layer("list",[[0,0,0,402,874,1,0],[75,0,0,402,874,1,0],[83,0,48,402,874,0,0],
                      [280,0,48,402,874,0,0],[297,0,0,402,874,1,0]]),
        layer("lake1",[[0,18,520,366,234,1,24],[75,18,520,366,234,1,24],
                       [83,18,568,366,234,0,24],[280,18,568,366,234,0,24],[297,18,520,366,234,1,24]]),
        layer("details",[[0,0,435,402,592,0,0],[82,0,435,402,592,0,0,"settle"],
                         [115,0,282,402,592,1,0],[264,0,282,402,592,1,0],[280,0,435,402,592,0,0]]),
        layer("lake0",[[0,18,192,366,234,1,24],[72,18,192,366,234,1,24],
                       [76,22,195,358,228,1,24,"settle"],[115,0,0,402,282,1,0],
                       [264,0,0,402,282,1,0,"settle"],[300,18,192,366,234,1,24]]),
        layer("nav",[[0,0,-12,402,130,0,0],[87,0,-12,402,130,0,0],[105,0,0,402,130,1,0],
                     [264,0,0,402,130,1,0],[275,0,-12,402,130,0,0]]),
        layer("status",[[0,0,0,402,65,1,0]])]
    plan = dict(version=1, viewport=[402,874], scale=3, frames=324,
                layout="full", device="iphone-17-pro-silver", palette="sage",
                background=PAPER, layers=layers,
                events=[dict(id="open",frame=72,x=238,y=324),dict(id="back",frame=261,x=41,y=89)])
    plan["ui"] = {"mode": "original", "brief": "Original trails renderer exercise, no target app."}
    (out/"scene.json").write_text(json.dumps(plan, indent=2)+"\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
