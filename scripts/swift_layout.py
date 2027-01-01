"""Solve UIKit anchor equations in window coordinates with the Cassowary algorithm."""

from functools import lru_cache


@lru_cache(maxsize=32)
def solve(views, rules):
    import kiwisolver as k

    solver = k.Solver()
    boxes = [[k.Variable(f"{i}_{j}") for j in range(4)] for i in range(len(views))]
    add = solver.addConstraint

    def strength(priority):
        if not 0 < priority <= 1000:
            raise ValueError(f"Invalid constraint priority {priority}")
        if priority == 1000:
            return k.strength.required
        # Kiwi uses weighted errors. Keep compression resistance stronger than hugging.
        if priority >= 750:
            return k.strength.create(priority - 749, 0, 0)
        if priority >= 250:
            return k.strength.create(0, priority - 249, 0)
        return k.strength.create(0, 0, priority)

    def anchor(i, attr, guide):
        if i < 0:
            return 0
        x,y,w,h = boxes[i]
        if guide:
            top,left,bottom,right = views[i][7:11]
            x,y,w,h = x+left, y+top, w-left-right, h-top-bottom
        return {"leading":x,"left":x,"trailing":x+w,"right":x+w,
                "top":y,"bottom":y+h,"width":w,"height":h,
                "centerX":x+w*0.5,"centerY":y+h*0.5}[attr]

    for i, data in enumerate(views):
        parent,x,y,w,h,fixed,_,*rest = data
        px,py = boxes[parent][:2] if parent >= 0 else (0,0)
        for var,position in zip(boxes[i], (px+x,py+y,w,h)):
            eq = var == position
            add(eq if fixed else eq | 0.001)
        for axis,var in enumerate(boxes[i][2:]):
            add(var>=0)
            natural = data[11+axis]
            if not fixed and natural >= 0:
                add((var<=natural) | strength(data[13+axis]))
                add((var>=natural) | strength(data[15+axis]))
    for a,attr,safe,relation,b,other,guide,factor,constant,priority in rules:
        lhs = anchor(a,attr,safe)
        rhs = anchor(b,other,guide)*factor+constant
        eq = {"equal":lhs==rhs, "lessThanOrEqual":lhs<=rhs, "greaterThanOrEqual":lhs>=rhs}[relation]
        add(eq | strength(priority))
    solver.updateVariables()
    result=[]
    for i, data in enumerate(views):
        parent=data[0]
        x,y,w,h=[v.value() for v in boxes[i]]
        if parent>=0:
            x-=boxes[parent][0].value()
            y-=boxes[parent][1].value()
        result.extend((x,y,w,h))
    return result
