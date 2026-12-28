"""Generate a bottom-crop typing demo. Each field state is a replaceable PNG."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"scripts"))
from phone_ui import View

BLUE, BLACK, MUTED = "#007aff", "#121215", "#74747b"
TITLE = "Call Alex"


def keyboard():
    v = View(402, 324, "#d4d7de")
    def key(x,y,w,word,utility=False):
        v.box(x,y+1,w,44,9,"#9699a1")
        v.box(x,y,w,44,9,"#b5bbc5" if utility else "#ffffff")
        if word:
            v.text(x+w/2,y+22,word,22 if len(word)==1 else 16,450,BLACK,"mm")
    for j,row in enumerate(["QWERTYUIOP","ASDFGHJKL","ZXCVBNM"]):
        for i,k in enumerate(row):
            key(4+(10-len(row))*20+40*i,12+56*j,34,k)
    key(4,124,44,"")
    v.draw.polygon([v.xy(x,y) for x,y in [(15,147),(26,135),(37,147),(32,147),
                                           (32,156),(20,156),(20,147)]],BLACK)
    key(354,124,44,"",True)
    v.line([(364,146),(371,138),(386,138),(386,154),(371,154),(364,146)],BLACK,1.5)
    v.line([(375,143),(381,149)],BLACK,1.5)
    v.line([(375,149),(381,143)],BLACK,1.5)
    key(4,180,90,"123",True)
    key(101,180,199,"space")
    key(307,180,91,"return",True)
    v.box(24,251,25,25,13,None,MUTED,1.9)
    for x in (32,40):
        v.box(x,259,2.4,2.4,1.2,MUTED)
    v.draw.arc(v.xy(30,257,43,270),25,155,fill=MUTED,width=5)
    v.box(360,250,10,17,5,MUTED)
    v.draw.arc(v.xy(356,252,374,271),0,180,fill=MUTED,width=5)
    v.line([(365,271),(365,277)],MUTED,2)
    v.line([(361,277),(369,277)],MUTED,2)
    return v


def build(out):
    out.mkdir(parents=True,exist_ok=False)
    base = View(402,874,"#f2f2f7")
    base.status()
    base.text(20,103,"Reminders",34,770,BLACK)
    for x,y,title,value,shade in [(18,150,"Scheduled","8","#ff3b30"),(205,150,"Flagged","2","#ff9500")]:
        base.box(x,y,179,114,22,"white")
        base.box(x+15,y+15,29,29,15,shade)
        base.text(x+160,y+32,value,26,690,BLACK,"rm")
        base.text(x+15,y+82,title,17,610,MUTED)
    base.text(20,341,"Today",35,760,BLUE)
    base.box(18,383,366,244,22,"white")
    for i,(task,when) in enumerate([("Pick up the prints","9:00 AM"),("Review the storyboard","11:30 AM"),
                                    ("Lunch with Sam","1:00 PM"),("Book train tickets","4:30 PM")]):
        y=383+61*i
        base.box(33,y+19,22,22,11,None,"#c4c5ca",1.6)
        base.text(68,y+30,task,16.5,460,BLACK)
        base.text(369,y+30,when,13,440,MUTED,"rm")
        if i<3:
            base.box(68,y+60,315,.33,0,"#dfdfe2")
    base.box(94,781,214,53,27,BLUE)
    base.line([(116,807),(130,807)],"white",2.3)
    base.line([(123,800),(123,814)],"white",2.3)
    base.text(142,807,"New Reminder",17,620,"white")
    base.save(out/"base.png")
    added=View(366,72)
    added.box(0,0,366,72,21,"white")
    added.box(15,24,22,22,11,None,"#c4c5ca",1.6)
    added.text(50,35,TITLE,17,500,BLACK)
    added.save(out/"added.png")
    View(402,874,"#00000066").save(out/"dim.png")
    sheet=View(402,240)
    sheet.box(0,0,401.67,270,30,"#f2f2f7")
    sheet.box(181,7,40,5,3,"#c6c6ca")
    sheet.text(20,42,"Cancel",17,470,BLUE)
    sheet.text(201,42,"New Reminder",17,660,BLACK,"mm")
    sheet.box(17,78,368,113,19,"white")
    sheet.box(34,134,350,.33,0,"#dedee1")
    sheet.text(34,162,"Notes",17,420,"#b1b1b5")
    sheet.save(out/"sheet.png")
    keyboard().save(out/"keyboard.png")
    for i in range(len(TITLE)+1):
        field=View(402,140)
        field.text(382,42,"Add",17,650,BLUE if i else "#a5a5aa","rm")
        field.text(34,106,TITLE[:i] or "Title",17,450,BLACK if i else "#b1b1b5")
        if i in (0,len(TITLE)):
            from phone_ui import font, INTER
            x=34+font(INTER,51,17,450).getlength(TITLE[:i])/3
            field.box(x,95,2,22,1,BLUE)
        field.save(out/f"field{i}.png")
    keys=[[0,0,323,402,240,1,0],[114,0,323,402,240,1,0],[145,0,882,402,240,1,0],
          [295,0,882,402,240,1,0,"decelerate"],[326,0,323,402,240,1,0]]
    def field_keys():
        return [[n,x,y,w,140,a,r,*curve] for n,x,y,w,h,a,r,*curve in keys]
    plan=dict(version=1,frames=355,viewport=[402,874],scale=3,layout="crop-bottom",
              device="iphone-17-pro-deep-blue",palette="pastel",layers=[
                  dict(image="base.png",keys=[[0,0,0,402,874,1,0]]),
                  dict(image="added.png",keys=[[0,18,661,366,72,0,0],[134,18,661,366,72,0,0,"settle"],
                                               [168,18,642,366,72,1,0],[325,18,642,366,72,1,0],[330,18,642,366,72,0,0]]),
                  dict(image="dim.png",keys=[[0,0,0,402,874,1,0],[114,0,0,402,874,1,0],[145,0,0,402,874,0,0],
                                             [295,0,0,402,874,0,0],[326,0,0,402,874,1,0]]),
                  dict(image="sheet.png",keys=keys),
                  dict(image="field0.png",keys=field_keys(),end=33),
                  dict(sequence=[f"field{i}.png" for i in range(1,len(TITLE)+1)],every=2,start=33,end=150,keys=field_keys()),
                  dict(image="field0.png",keys=field_keys(),start=150),
                  dict(image="keyboard.png",keys=[[0,0,550,402,324,1,0],[114,0,550,402,324,1,0],
                                                  [145,0,874,402,324,1,0],[295,0,874,402,324,1,0,"decelerate"],
                                                  [326,0,550,402,324,1,0]])],
              events=[dict(id="add",x=366,y=365,frame=111),dict(id="new",x=173,y=806,frame=292)])
    plan["ui"] = {"mode": "original", "brief": "Original reminders renderer exercise, no target app."}
    (out/"scene.json").write_text(json.dumps(plan,indent=2)+"\n")


if __name__=="__main__":
    build(Path(sys.argv[1]))
