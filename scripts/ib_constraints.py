"""Translate supported Interface Builder equations. Never evaluate document code."""

import math

ATTRS = {"top","bottom","left","right","leading","trailing","centerX","centerY","width","height"}
RELATIONS = {"equal","greaterThanOrEqual","lessThanOrEqual"}


def ratio(raw):
    parts = raw.split(":")
    if len(parts)>2:
        raise ValueError("Invalid constraint multiplier")
    divisor = float(parts[1]) if len(parts)==2 else 1
    if not divisor:
        raise ValueError("Zero constraint divisor")
    value = float(parts[0])/divisor
    if not math.isfinite(value) or value<=0:
        raise ValueError("Invalid constraint multiplier")
    return value


def compile_rules(scene,root,insets):
    from swift_storyboard import frame, number
    variables = dict(scene.nodes)
    guides = {}
    records = []
    for item in root.iter():
        key = item.get("id")
        if key not in scene.nodes:
            continue
        for guide in item.findall("viewLayoutGuide[@key='safeArea']"):
            guides[guide.attrib["id"]] = key
            variables[guide.attrib["id"]] = scene.nodes[key]+".safeAreaLayoutGuide"
        for c in item.findall("./constraints/constraint"):
            records.append((key,c))
    if root.find(".//variation") is not None:
        raise ValueError("Select the active size class before importing constraint variations")
    margins = {}
    edges = {"top":0,"leading":1,"left":1,"bottom":2,"trailing":3,"right":3}
    _,_,w,h = frame(root)
    children={v.get("id"):v for v in root.findall("./subviews/*")}
    rules=[]
    for owner,c in records:
        a,b = c.get("firstItem",owner),c.get("secondItem")
        attr=c.attrib["firstAttribute"]
        other=c.get("secondAttribute",attr) if b else "notAnAttribute"
        rel=c.get("relation","equal")
        if a not in variables or (b and b not in variables):
            raise ValueError("Unknown layout item for "+c.attrib["id"])
        if attr not in ATTRS or (b and other not in ATTRS) or rel not in RELATIONS:
            raise ValueError(f"Unsupported layout equation {attr} {rel} {other}")
        k=number(c.get("constant","0"))
        m=ratio(c.get("multiplier","1"))
        priority=number(c.get("priority","1000"))
        if not 0<priority<=1000:
            raise ValueError("Invalid layout priority")
        # A required edge equality against a direct child gives the saved
        # safe-area boundary even when the XML has no explicit inset record.
        if attr==other and attr in edges and rel=="equal" and m==1 and priority==1000:
            for guide,child,delta in ((a,b,k),(b,a,-k)):
                if guides.get(guide)==root.get("id") and child in children:
                    x,y,cw,ch=frame(children[child])
                    i=edges[attr]
                    pos=(y,x,y+ch,x+cw)[i]+delta
                    margin=(pos,pos,h-pos,w-pos)[i]
                    if margin>=0:
                        margins.setdefault(i,[]).append(margin)
        var="rule"+str(len(rules))
        target=variables[b] if b else "nil"
        scene.lines.append(f"let {var} = NSLayoutConstraint(item:{variables[a]},attribute:.{attr},relatedBy:.{rel},toItem:{target},attribute:.{other},multiplier:{m},constant:{k})")
        scene.lines.append(f"{var}.priority = UILayoutPriority({priority})")
        if c.get("id"):
            scene.constraint_ids[c.get("id")]=var
        rules.append(var)
    if insets is None:
        if any(max(v)-min(v)>1 for v in margins.values()):
            raise ValueError("Conflicting safe area readings. Specify --safe-area TOP LEFT BOTTOM RIGHT")
        insets = [margins.get(i,[0])[0] for i in range(4)]
        if guides:
            scene.notes.add("Safe area inferred from saved edge equalities. Unspecified edges use zero.")
    top,left,bottom,right=map(number,insets)
    if min(top,left,bottom,right)<0:
        raise ValueError("Negative safe area")
    scene.insets = [top,left,bottom,right]
    scene.lines.append(f"v0.safeAreaInsets = UIEdgeInsets(top:{top},left:{left},bottom:{bottom},right:{right})")
    if rules:
        scene.lines.append("NSLayoutConstraint.activate(["+",".join(rules)+"])")
        scene.notes.add("Linear constraints with saved frame stays and portable intrinsic metrics.")
    return len(rules)
