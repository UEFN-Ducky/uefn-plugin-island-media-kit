"""Callouts: spotlight, magnifier, click rings, hidden areas, time codes and badges."""
from __future__ import annotations

import math

from ..catalog import FONT
from ..export import draws, num
from .color import part, toned
from .damage import coarser, flat
from .light import spot_at


@draws("spot")
def spot(d, src, dst):
    x, y = spot_at(d)
    body = "st(2,clip((hypot((ld(0)-%s)*%s,ld(1)-%s)-%s)/%s,0,1));" % (x, d.vary(lambda i: 100 / d.q[i]["wide"]), y, part(d, "size", d.s / 100), part(d, "soft", d.s / 100))
    d.run([src, d.field("1-%s*ld(2)*ld(2)*(3-2*ld(2))" % part(d, "dim"), alpha="1", body=body)], dst, "blend=all_mode=multiply")


@draws("rings")
def rings(d, src, dst):
    x, y = spot_at(d)
    k = d.vary(lambda i: min(1, ((d.t[i] + 1e-6) % d.q[i]["every"] if d.q[i]["every"] > 0 else d.t[i]) / d.q[i]["time"]))
    body = "st(2,hypot(ld(0)-%s,ld(1)-%s)/%s);st(3,%s);st(4,(ld(2)-.25-.75*ld(3))/.09);" % (x, y, part(d, "size", d.s / 100), k)
    (rgb,) = toned(d, "color")
    light = d.field(*rgb, alpha="max((1-ld(3))*exp(-ld(4)*ld(4)),%s*clip((.45-ld(2))/.08,0,1))" % part(d, "halo"), body=body)
    d.atop(src, dst, [(light, lambda i: 0, lambda i: 0)])


@draws("loupe")
def loupe(d, src, dst):
    q = d.q[0]
    size = max(4, 2 * math.floor(q["size"] / 200 * d.s + .5))
    ring = min(size / 2, q["ring"] / 100 * d.s)
    base, copy = d.fork(src, 2)
    big = d.camera(copy, d.label(), lambda i: (d.q[i]["zoom"] / 100, (.5 - d.q[i]["px"] / 100) * d.w, (.5 - d.q[i]["py"] / 100) * d.h, 0, d.q[i]["px"] / 100, d.q[i]["py"] / 100))
    disc = "255*clip(%d-hypot(X+.5-W/2,Y+.5-H/2)+.5,0,1)" % (size // 2)
    glass = d.then_mode([d.then(big, "crop=%d:%d:%d:%d:exact=1" % (size, size, (d.w - size) // 2, (d.h - size) // 2)), d.still(size, size, ["255"] * 3, alpha=disc)], "multiply")
    at = [lambda i: math.floor(d.q[i]["tx"] / 100 * d.w - size / 2 + .5), lambda i: math.floor(d.q[i]["ty"] / 100 * d.h - size / 2 + .5)]
    base = d.then_two(d.then_two(base, d.still(size, size, flat(d, "var(--bg)"), alpha=disc), *at), glass, *at)
    if ring > 0:
        base = d.then_two(base, d.still(size, size, flat(d, "color"), alpha=disc + "*clip(hypot(X+.5-W/2,Y+.5-H/2)-%s+.5,0,1)" % num(size / 2 - ring)), *at)
    d.run(base, dst)


@draws("redact")
def redact(d, src, dst):
    q = d.q[0]
    w, h = max(2, math.floor(q["wide"] / 100 * d.w + .5)), max(2, math.floor(q["tall"] / 100 * d.h + .5))
    x = [min(d.w - w, max(0, math.floor(v["px"] / 100 * d.w - w / 2 + .5))) for v in d.q]
    y = [min(d.h - h, max(0, math.floor(v["py"] / 100 * d.h - h / 2 + .5))) for v in d.q]
    if q["how"] == "solid":
        d.atop(src, dst, [(d.still(w, h, flat(d, "color")), lambda i: x[i], lambda i: y[i])])
        return
    base, copy = d.fork(src, 2)
    hidden = coarser(d, copy, lambda i: d.q[i]["strength"] / 100 * d.s) if q["how"] == "blocks" else d.blur(copy, d.label(), lambda i: d.q[i]["strength"] / 200 * d.s)
    piece = d.then(hidden, d.live("crop", "w=%d:h=%d:exact=1" % (w, h), x=lambda i: str(x[i]), y=lambda i: str(y[i])))
    d.run(d.then_two(base, piece, lambda i: x[i], lambda i: y[i]), dst)


# ---- the pixel font ----
def bits(sign):
    """A sign as one whole number: 7 rows of 5 dots, the first dot is the highest bit."""
    value = 0
    for row in FONT[sign]:
        value = value * 32 + row
    return value


DIGITS = [bits(str(n)) for n in range(10)]


def digit(value):
    text = str(DIGITS[9])
    for n in range(8, -1, -1):
        text = "if(eq(ld(3),%d),%d,%s)" % (n, DIGITS[n], text)
    return "st(3,%s);%s" % (value, text)


def stamp(d, src, dst, cells, lit=None):
    """cells: for each sign an expression that gives its dots. lit: the square before them is on where this is not 0."""
    q, lead = d.q[0], 0 if lit is None else 8
    dot = max(1, math.floor(q["size"] / 100 * d.s / 7 + .5))
    w, h = len(cells) * 6 - 1 + 4 + lead, 11
    pick = cells[-1]
    for k in range(len(cells) - 2, -1, -1):
        pick = "if(eq(ld(0),%d),%s,%s)" % (k, cells[k], pick)
    body = "st(0,floor((X-{o})/6));st(1,X-{o}-ld(0)*6);st(2,Y-2);st(4,if(gte(X,{o})*lt(X,{e})*lt(ld(1),5)*gte(ld(2),0)*lt(ld(2),7),mod(floor(({p})/pow(2,34-ld(2)*5-ld(1))),2),0));".format(o=2 + lead, e=w - 2, p=pick)
    if lit is not None:
        body += "st(4,if(between(X,2,6)*between(Y,3,7),gt(%s,0),ld(4)));" % lit
    ink, back = flat(d, "color"), flat(d, "back")
    planes = {c: body + "if(ld(4),%s,%s)" % (ink[k], back[k]) for k, c in enumerate("rgb")}
    plate = d.paint(w, h, "gbrap", "scale=%d:%d:flags=neighbor" % (w * dot, h * dot), **planes, a=body + "if(ld(4),255,%s)" % num(255 * q["plate"] / 100 + .5))
    w, h, edge, place = w * dot, h * dot, math.floor(d.s * .05 + .5), q["place"]
    x = edge if place[1] == "l" else d.w - edge - w if place[1] == "r" else (d.w - w) // 2
    y = edge if place[0] == "t" else d.h - edge - h if place[0] == "b" else (d.h - h) // 2
    d.atop(src, dst, [(plate, lambda i: x, lambda i: y)])


@draws("timecode")
def timecode(d, src, dst):
    q = d.q[0]
    up, full = q["way"] == "up", q["style"] == "full"
    now = "max(0,%s%s%s)" % (repr(float(q["from"])), "+" if up else "-", d.clock())
    sec = "floor(%s+0.000001)" % now if full or up else "ceil(%s-0.000001)" % now

    def pair(value):
        return [digit("floor(%s/10)" % value), digit("mod(%s,10)" % value)]
    colon = [str(bits(":"))]
    minutes, seconds = pair("mod(floor(%s/60),60)" % sec), pair("mod(%s,60)" % sec)
    if full:
        cells = pair("mod(floor(%s/3600),100)" % sec) + colon + minutes + colon + seconds + colon + pair("floor((%s-%s)*%s+0.0001)" % (now, sec, num(q["fps"])))
    elif q["style"] == "ms":
        cells = minutes + colon + seconds
    else:
        cells = pair("mod(%s,100)" % sec)[0 if (q["from"] + d.len if up else q["from"]) >= 10 else 1:]
    stamp(d, src, dst, cells)


@draws("badge")
def badge(d, src, dst):
    q = d.q[0]
    stamp(d, src, dst, [str(bits(c)) for c in q["text"]], "1" if q["blink"] <= 0 else "lt(mod(%s*%s+0.000001,1),.5)" % (d.clock(), num(q["blink"])))
