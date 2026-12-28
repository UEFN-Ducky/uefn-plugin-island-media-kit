"""Shapes: each pixel is taken from another place."""
from __future__ import annotations

import math

from ..export import draws, num
from .color import part
from .light import spot_at


def polar(d):
    """The middle in ld(4), ld(5), the way from it in ld(6), ld(7), how far in ld(8)."""
    return "st(4,%s);st(5,%s);st(6,ld(0)-ld(4));st(7,ld(1)-ld(5));st(8,hypot(ld(6),ld(7)));" % spot_at(d)


@draws("kaleido")
def kaleido(d, src, dst):
    turn = "(%s+%s)" % (part(d, "turn", math.pi / 180), d.moved("spin", math.pi / 180))
    wedge = d.vary(lambda i: 2 * math.pi / math.floor(d.q[i]["count"] + .5), 1e-7)
    body = polar(d) + "st(9,%s);st(3,atan2(ld(7),ld(6))-%s);st(3,ld(3)-floor(ld(3)/ld(9))*ld(9));st(9,min(ld(3),ld(9)-ld(3)));" % (wedge, turn)
    d.warp(src, dst, body + "st(2,ld(4)+ld(8)*cos(ld(9)));st(3,ld(5)+ld(8)*sin(ld(9)));")


@draws("bulge")
def bulge(d, src, dst):
    power = d.vary(lambda i: d.q[i]["amount"] / 100 if d.q[i]["amount"] >= 0 else 1 / (1 - d.q[i]["amount"] / 100) - 1)
    body = polar(d) + "st(9,ld(8)/%s);st(9,if(lt(ld(9),1),pow(max(ld(9),.0001),%s),1));" % (part(d, "radius", d.s / 100), power)
    d.warp(src, dst, body + "st(2,ld(4)+ld(6)*ld(9));st(3,ld(5)+ld(7)*ld(9));")


@draws("swirl")
def swirl(d, src, dst):
    body = polar(d) + "st(9,max(0,1-ld(8)/%s));st(9,%s*ld(9)*ld(9));" % (part(d, "radius", d.s / 100), part(d, "angle", math.pi / 180))
    d.warp(src, dst, body + "st(2,ld(4)+ld(6)*cos(ld(9))-ld(7)*sin(ld(9)));st(3,ld(5)+ld(6)*sin(ld(9))+ld(7)*cos(ld(9)));")


@draws("wave")
def wave(d, src, dst):
    way, size, length, time = d.q[0]["way"], part(d, "amount", d.s / 100), part(d, "length", d.s / 100), d.moved("speed")

    def along(mine, other, still):
        return "st(%d,ld(%d)%s);" % (mine + 2, mine, "" if way == still else "+%s*sin(2*PI*(ld(%d)/%s+%s))" % (size, other, length, time))
    d.warp(src, dst, along(0, 1, "up") + along(1, 0, "side"))


@draws("ripple")
def ripple(d, src, dst):
    body = polar(d) + "st(8,max(ld(8),.001));st(9,%s*sin(2*PI*(ld(8)/%s-%s))*exp(-ld(8)/%s)/ld(8));" % (part(d, "amount", d.s / 100), part(d, "length", d.s / 100), d.moved("speed"), part(d, "reach", d.s / 100))
    d.warp(src, dst, body + "st(2,ld(0)+ld(6)*ld(9));st(3,ld(1)+ld(7)*ld(9));")


@draws("lens")
def lens(d, src, dst):
    half = num(d.w / 2), num(d.h / 2)
    body = "st(6,ld(0)-%s);st(7,ld(1)-%s);st(9,%s*(1+%s*4*(ld(6)*ld(6)+ld(7)*ld(7))));" % (*half, d.vary(lambda i: 100 / d.q[i]["zoom"]), d.vary(lambda i: d.q[i]["amount"] / 100 / (d.w ** 2 + d.h ** 2), 1e-12))
    d.warp(src, dst, body + "st(2,%s+ld(6)*ld(9));st(3,%s+ld(7)*ld(9));" % half)


@draws("fringe")
def fringe(d, src, dst):
    ends = []
    for k, (c, one) in enumerate(zip("bgr", d.fork(d.then(src, "premultiply=inplace=1"), 3))):
        one = d.then(one, "colorchannelmixer=" + ":".join("%s%s=%d" % (v, v, v == c) for v in "rgb"))
        ends.append(d.camera(one, d.label(), lambda i, k=k: (1 + k * d.q[i]["amount"] / 100, 0, 0, 0, .5, .5), plain=True) if k else one)
    d.run(d.then_mode([d.then_mode(ends[:2], "addition"), ends[2]], "addition"), dst, "unpremultiply=inplace=1")
