"""Old and broken pictures: tubes, tape, dirt, lost blocks and signals."""
from __future__ import annotations

import math

from ..export import draws, num
from ..stack import PRIME, hashed
from .classic import specks
from .color import LUM, part, steps, toned


def random(place, seed, slot):
    """stack.hashed inside an expression: 0..1 from a whole number and a seed, in register ``slot``."""
    chain = "st({s},mod(({n})*7919+{k},{p}));st({s},mod(ld({s})*ld({s})+ld({s})*31+7,{p}));st({s},mod(ld({s})*ld({s})+ld({s})*17+3,{p})/{p});"
    return chain.format(s=slot, n=place, k=seed * 104729 + 17, p=PRIME)


def flat(d, key):
    """Red, green and blue of a color, for a picture of its own."""
    return [str(int(v)) for v in d.color(d.q[0][key] if key in d.q[0] else key)]


@draws("crt")
def crt(d, src, dst):
    q = d.q[0]
    w, h, gap = num(d.w / 2), num(d.h / 2), num(max(2, q["gap"] / 100 * d.h))
    bend = "st(4,ld(0)/{w}-1);st(5,ld(1)/{h}-1);st(6,ld(4)*(1+{k}*ld(5)*ld(5)));st(7,ld(5)*(1+{k}*ld(4)*ld(4)));".format(w=w, h=h, k=num(q["curve"] / 100))
    curved = d.label()
    d.warp(src, curved, bend + "st(2,clip(ld(6),-1,1)*{w}+{w});st(3,clip(ld(7),-1,1)*{h}+{h});".format(w=w, h=h))
    cover = "(floor((Y+1)/{g})*{g}/2+min(mod(Y+1,{g}),{g}/2)-floor(Y/{g})*{g}/2-min(mod(Y,{g}),{g}/2))".format(g=gap)
    inside = "clip((1-abs(ld(6)))*{w}+.5,0,1)*clip((1-abs(ld(7)))*{h}+.5,0,1)".format(w=w, h=h)
    dark = "1-(1-%s*%s)*(1-%s*pow(min(1,(ld(6)*ld(6)+ld(7)*ld(7))/2),2))*%s" % (num(q["lines"] / 100), cover, num(q["corners"] / 100), inside)
    glass = d.field(*[num(int(v) / 255) for v in flat(d, "var(--bg)")], alpha=dark, body=bend)
    d.atop(curved, dst, [(glass, lambda i: 0, lambda i: 0)])


@draws("dust")
def dust(d, src, dst):
    q, rgb, layers = d.q[0], flat(d, "color"), []
    cell, size = max(8, math.floor(d.s * .09 + .5)), q["size"] / 100 * d.s
    across, down = math.ceil(d.w / cell), math.ceil(d.h / cell)
    ticks = [d.tick(i, "rate") for i in range(d.n)]

    def chance(i, n):
        return hashed(ticks[i] * 64 + n, d.seed)
    if q["amount"] > 0:
        # Drawn once at half the size, at most one speck in each cell of a sheet twice the frame.
        body = "st(0,(X+.5)*2);st(1,(Y+.5)*2);st(2,floor(ld(0)/{c}));st(3,floor(ld(1)/{c}));st(4,(ld(3)*4099+ld(2))*4);".format(c=cell)
        body += random("ld(4)", 31, 5) + random("ld(4)+1", 31, 6) + random("ld(4)+2", 31, 7) + random("ld(4)+3", 31, 8)
        body += "if(lt(ld(5),%s),clip((%s*(.35+.65*ld(6))-hypot(ld(0)-(ld(2)+.25+.5*ld(7))*%d,ld(1)-(ld(3)+.25+.5*ld(8))*%d))/2+.5,0,1)*%s,0)" % (num(q["amount"] / 100 * .3), num(size), cell, cell, num(255 * q["strength"] / 100))
        sheet = d.still(across * cell, down * cell, rgb, alpha=body)
        moved = d.live("crop", "w=%d:h=%d:exact=1" % (d.w, d.h), x=lambda i: str(math.floor(chance(i, 0) * across * cell)), y=lambda i: str(math.floor(chance(i, 1) * down * cell)))
        layers.append((d.then(d.hold(d.then(sheet, "scale=%d:%d:flags=bilinear" % (2 * across * cell, 2 * down * cell))), moved), lambda i: 0, lambda i: 0))
    count = [math.floor(v["scratches"] + .5) for v in d.q]
    for k in range(max(count)):
        line = d.still(max(1, math.floor(d.s / 700 + .5)), d.h, rgb, alpha=num(153 * q["strength"] / 100))
        layers.append((line, lambda i, k=k: math.floor(chance(i, 3 + k * 2) * d.w) if k < count[i] and chance(i, 2 + k * 2) < .6 else d.w, lambda i: 0))
    d.atop(src, dst, layers) if layers else d.run(src, dst)


@draws("tape")
def tape(d, src, dst):
    high = max(1, math.floor(d.h / 270 + .5))
    rows, rgb = math.ceil(d.h / high), flat(d, "color")
    ticks = [d.tick(i, "rate") for i in range(d.n)]
    roll = d.vary(lambda i: ((d.t[i] * d.q[i]["roll"] + .4) % 1) * 1.2 - .1)
    body = random("%s*2053+Y" % d.ticks("rate"), d.seed, 1) + "st(2,((Y+.5)*%s-%s)/.08);" % (num(high / d.h), roll)
    body += "%d-floor((%s*(ld(1)*2-1)+%s*if(mod(Y,2),1,-1)+if(lt(abs(ld(2)),1),%s*(1-ld(2)*ld(2))*(.6+.4*ld(1)),0))*%s+.5)" % (d.w, part(d, "jitter", 1), part(d, "comb", 1), part(d, "tear", 1), num(d.w / 100))
    torn = d.across(src, d.label(), body, (2, rows), (math.ceil(d.w / 2), high), wrap=True)
    count, layers, length = [math.floor(q["drops"] + .5) for q in d.q], [], math.ceil(d.w * .35)
    for k in range(max(count)):
        def chance(i, n, k=k):
            return hashed(ticks[i] * 97 + k * 3 + n, d.seed + 3)
        streak = d.still(length, high * 2, rgb, alpha="216.75*(1-(X+.5)/%d)" % length)
        layers.append((streak, lambda i, k=k, chance=chance: math.floor((chance(i, 1) * 1.2 - .2) * d.w) if k < count[i] and chance(i, 0) < .5 else d.w, lambda i, chance=chance: math.floor(chance(i, 2) * d.h)))
    d.atop(torn, dst, layers) if layers else d.run(torn, dst)


@draws("blocks")
def blocks(d, src, dst):
    size = max(2, math.floor(d.q[0]["size"] / 100 * d.w + .5))
    grid = math.ceil(d.w / size), math.ceil(d.h / size)
    place = "%s*4099+(Y*201+X)*2" % d.ticks("rate")
    body = random(place, d.seed, 1) + random(place + "+1", d.seed, 2)
    body += "%d+if(lt(ld(1),%s),clip(X*%d+floor((ld(2)*2-1)*%s+.5),0,%d)-X*%d,0)" % (d.w, part(d, "chance"), size, part(d, "shift", d.w / 100), d.w - size, size)
    d.across(src, dst, body, grid, (size, size))


@draws("displace")
def displace(d, src, dst):
    picture, light = d.fork(src, 2)
    grey = "colorchannelmixer=" + ":".join("g%s=%s" % item for item in (("r", .2126), ("g", .7152), ("b", .0722)))
    moves = d.then(light, "premultiply=inplace=1", grey, "extractplanes=g", "format=gray16le", d.live("lut", "", y=lambda i: "floor((val/65535*2-1)*%s+%s)" % (num(d.q[i]["amount"] / 100 * d.w), num(d.w + .5))))
    d.across(picture, dst, moves)


def luminance():
    return "colorchannelmixer=" + ":".join("%s%s=%s" % (to, c, v) for to in "rgb" for c, v in (("r", .2126), ("g", .7152), ("b", .0722)))


@draws("compress")
def compress(d, src, dst):
    shape, sharp, copy = d.fork(src, 3)
    coarse, grey = d.fork(coarser(d, copy, lambda i: d.q[i]["size"] / 100 * d.w), 2)
    mixed = d.then([coarse, d.then(sharp, luminance()), d.then(grey, luminance())], "mix=inputs=3:weights='1 1 -1':scale=1:planes=7", steps(d, lambda i: int(d.q[i]["steps"] + .5)))
    d.run([mixed, d.then(shape, "alphaextract")], dst, "alphamerge")


def coarser(d, src, size):
    """In blocks of ``size(i)`` pixels, like the pixelate effect."""
    def count(side):
        return lambda i: str(max(1, math.floor(side / max(1, size(i)) + .5)))
    return d.then(src, "premultiply=inplace=1", d.live("scale", "flags=area", w=count(d.w), h=count(d.h)), "scale=%d:%d:flags=neighbor" % (d.w, d.h), "unpremultiply=inplace=1")


@draws("signal")
def signal(d, src, dst):
    ticks = [d.tick(i, "rate") for i in range(d.n)]
    lost = [hashed(k // 3, d.seed + 7) < q["chance"] / 100 for k, q in zip(ticks, d.q)]
    if any(lost):
        specks(d, src, dst, lambda i: d.q[i]["noise"] / 100 if lost[i] else 0, d.q[0]["size"], ticks)
    else:
        d.run(src, dst)


@draws("halftone")
def halftone(d, src, dst):
    q = d.q[0]
    pitch, turn = q["size"] / 100 * d.s, math.radians(q["angle"])
    shape, copy = d.fork(src, 2)
    soft = d.blur(copy, d.label(), lambda i: pitch * .3)
    ink = q["kind"] == "ink"
    if ink:
        soft = d.then(soft, luminance())
    c, s = num(math.cos(turn)), num(math.sin(turn))
    dots = d.field(".5+.25*(cos(2*PI*(ld(0)*{c}+ld(1)*{s})/{z})+cos(2*PI*(ld(1)*{c}-ld(0)*{s})/{z}))".format(c=c, s=s, z=num(pitch)))
    dark, light = toned(d, "ink", "paper")
    # mix keeps half of the sum; the lookup makes the dots' edges steep again.
    curve = "clip((val/255*2-1)*8+.5,0,1)"
    lut = "lutrgb=" + ":".join("%s='255*%s+.5'" % (name, "(%s+(%s-%s)*%s)" % (dark[k], light[k], dark[k], curve) if ink else curve) for k, name in enumerate("rgb"))
    printed = d.then([soft, dots], "mix=inputs=2:weights='1 1':scale=.5:planes=7:duration=first", lut)
    d.run([printed, d.then(shape, "alphaextract")], dst, "alphamerge")


@draws("edges")
def edges(d, src, dst):
    q = d.q[0]
    z = max(1, q["width"] / 100 * d.s)
    w, h = (max(2, math.floor(v / z + .5)) for v in (d.w, d.h))
    base, copy = d.fork(src, 2)
    rgb = [int(v) for v in d.color(q["color"])]
    lines = d.then(copy, "premultiply=inplace=1", "scale=%d:%d:flags=area" % (w, h), luminance(), "sobel=planes=7", "colorchannelmixer=ar=1:aa=0",
                   d.live("lutrgb", "r=%d:g=%d:b=%d" % tuple(rgb), a=lambda i: "(val-%s)*4+0.5" % num(255 * d.q[i]["from"] / 100)), "scale=%d:%d:flags=bilinear" % (d.w, d.h))
    if q["back"]:
        base = d.then(base, d.wash(q["back"], lambda i: 1))
    d.atop(base, dst, [(lines, lambda i: 0, lambda i: 0)])


@draws("emboss")
def emboss(d, src, dst):
    q = d.q[0]
    far = max(1, q["depth"] / 100 * d.s)
    x, y = (math.floor(f(math.radians(q["angle"])) * far + .5) for f in (math.cos, math.sin))
    shape, one, two = d.fork(src, 3)

    def shifted(label, way):
        clip = [max(-255, min(255, v * way)) for v in (x, y)]
        return d.then(label, "premultiply=inplace=1", luminance(), "rgbashift=edge=smear:" + ":".join("%s%s=%d" % (c, a, v) for c in "rgb" for a, v in zip("hv", clip)))
    k = q["strength"] / 200
    grey = d.still(d.w, d.h, color="0x808080")
    relief = d.then([shifted(one, -1), shifted(two, 1), grey], "mix=inputs=3:weights='%s %s 1':scale=1:planes=7:duration=first" % (num(k), num(-k)))
    d.run([relief, d.then(shape, "alphaextract")], dst, "alphamerge")
