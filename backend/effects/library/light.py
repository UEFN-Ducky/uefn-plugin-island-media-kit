"""Focus, motion and light: blurs along a path, sharp areas, leaks, flares and shadows."""
from __future__ import annotations

import math

from ..export import draws, num
from ..stack import hashed
from .color import part, toned


def aim(degrees, length=1.):
    return math.cos(math.radians(degrees)) * length, math.sin(math.radians(degrees)) * length


def spot_at(d, x="px", y="py"):
    """A place that is a setting, in pixels."""
    return d.vary(lambda i: d.q[i][x] / 100 * d.w, .05), d.vary(lambda i: d.q[i][y] / 100 * d.h, .05)


@draws("motionBlur")
def motion_blur(d, src, dst):
    if not any(q["length"] > 0 for q in d.q):
        d.run(src, dst)
        return

    def place(a, b, k, step):
        return d.slide(a, b, lambda i: aim(d.q[i]["angle"], d.q[i]["length"] / 100 * d.w)[0] * k, lambda i: aim(d.q[i]["angle"], d.q[i]["length"] / 100 * d.w)[1] * k)
    d.smear(src, dst, 3, place)


@draws("zoomBlur")
def zoom_blur(d, src, dst):
    if not any(q["amount"] > 0 for q in d.q):
        d.run(src, dst)
        return
    zoom = d.q[0]["kind"] == "zoom"

    def place(a, b, k, step):
        def pose(i):
            q = d.q[i]
            return ((1 + q["amount"] / 100) ** (k + 1.5 / 4 ** step) if zoom else 1, 0, 0, 0 if zoom else math.radians(q["amount"] * k), q["px"] / 100, q["py"] / 100)
        return d.camera(a, b, pose, "open" if zoom else "mirror", plain=True)
    d.smear(src, dst, 3, place)


@draws("tiltShift")
def tilt_shift(d, src, dst):
    x, y = spot_at(d)
    sharp, copy = d.fork(src, 2)
    soft = d.blur(copy, d.label(), lambda i: d.q[i]["radius"] / 100 * d.s)
    if d.q[0]["shape"] == "circle":
        far = "hypot(ld(0)-%s,ld(1)-%s)" % (x, y)
    else:
        a, b = (d.vary(lambda i, k=k: aim(d.q[i]["angle"] + 90)[k]) for k in (0, 1))
        far = "abs((ld(0)-%s)*%s+(ld(1)-%s)*%s)" % (x, a, y, b)
    body = "st(2,clip((%s-%s)/%s,0,1));" % (far, part(d, "size", d.s / 200), part(d, "soft", d.s / 100))
    mask = "ld(2)*ld(2)*(3-2*ld(2))"
    d.choose(sharp, soft, d.field(mask, alpha=mask, body=body), dst)


@draws("sharpen")
def sharpen(d, src, dst):
    sharp, copy = d.fork(d.then(src, "premultiply=inplace=1"), 2)
    soft = d.then(copy, d.live("gblur", "steps=3", sigma=lambda i: num(d.q[i]["radius"] / 100 * d.s)))
    # Commands for mix ride on its first input; a space would end the command, a bar does not.
    text = d.live("mix", "inputs=2:scale=1:planes=7", weights=lambda i: "%s|%s" % (num(1 + d.q[i]["amount"] / 100), num(-d.q[i]["amount"] / 100)))
    if text.startswith("sendcmd="):
        command, text = text.rsplit(",mix@", 1)
        sharp, text = d.then(sharp, command), "mix@" + text
    d.run([sharp, soft], dst, text, "unpremultiply=inplace=1")


@draws("leak")
def leak(d, src, dst):
    one, two = toned(d, "color", "second")
    size = d.vary(lambda i: d.q[i]["size"] / 100 * d.w, .05)
    body = ""
    for i in range(3):
        a, b, c = (hashed(i * 3 + n, d.seed) for n in range(3))
        y = "%s+%s*sin(%s+%s)" % (num(a * d.h), num(.35 * d.h), d.moved("speed", math.tau * (.6 + .8 * b)), num(math.tau * c))
        body += "st(%d,exp(-%d*(pow((ld(0)-%s)/%s,2)+pow((ld(1)-(%s))/%s,2))));" % (2 + i, 4 if i == 2 else 2, num((1.02 if i % 2 else -.02) * d.w), size, y, size)
    k = part(d, "strength")
    d.light(src, dst, *("%s*(%s*(ld(2)+ld(4))+%s*ld(3))" % (k, one[c], two[c]) for c in range(3)), body=body)


@draws("flare")
def flare(d, src, dst):
    x, y = spot_at(d)
    size, (rgb,) = part(d, "size", d.s / 100), toned(d, "color")
    body = "st(2,ld(0)-%s);st(3,ld(1)-%s);st(4,%s);st(5,exp(-9*hypot(ld(2),ld(3))/ld(4)));" % (x, y, size)
    body += "st(6,ld(5)+.35*exp(-3*hypot(ld(2),ld(3))/ld(4))+.5*exp(-60*abs(ld(3))/ld(4)-2*abs(ld(2))/ld(4)));"
    for bright, radius, soft, way in ((.18, .05, .02, 1.35), (.14, .09, .03, 1.7), (.1, .16, .04, 2.3)):
        body += "st(6,ld(6)+%s*clip((%s-hypot(ld(2)-(%s-%s)*%s,ld(3)-(%s-%s)*%s)/ld(4))/%s,0,1));" % (bright, radius, num(d.w / 2), x, way, num(d.h / 2), y, way, soft)
    k = part(d, "strength")
    d.light(src, dst, *("%s*(%s*ld(6)+.7*ld(5)*ld(5))" % (k, rgb[c]) for c in range(3)), body=body)


@draws("sweep")
def sweep(d, src, dst):
    (rgb,) = toned(d, "color")

    def at(i):
        q = d.q[i]
        wide, (a, b) = q["width"] / 100 * d.s, aim(q["angle"])
        k = ((d.t[i] + 1e-6) % q["every"] if q["every"] > 0 else d.t[i]) / q["time"]
        return ((abs(a) * d.w + abs(b) * d.h) / 2 + 2 * wide) * (2 * k - 1) / wide if k < 1 else 1e4
    a, b = (d.vary(lambda i, k=k: aim(d.q[i]["angle"])[k]) for k in (0, 1))
    body = "st(2,((ld(0)-%s)*%s+(ld(1)-%s)*%s)/%s-%s);st(2,%s*exp(-ld(2)*ld(2)));" % (num(d.w / 2), a, num(d.h / 2), b, d.vary(lambda i: d.q[i]["width"] / 100 * d.s, .02), d.vary(at, .003), part(d, "strength"))
    d.light(src, dst, *("%s*ld(2)" % c for c in rgb), body=body)


@draws("shadow")
def shadow(d, src, dst):
    top, copy = d.fork(src, 2)
    rgb = [int(v) for v in d.color(d.q[0]["color"])]
    cast = d.then(copy, "lutrgb=r=%d:g=%d:b=%d" % tuple(rgb), d.live("gblur", "steps=3:planes=8", sigma=lambda i: num(d.q[i]["blur"] / 100 * d.s)), d.live("lutrgb", "", a=lambda i: "val*%s+0.5" % num(d.q[i]["strength"] / 100)))
    off = [[math.floor(v + .5) for v in aim(q["angle"], q["distance"] / 100 * d.s)] for q in d.q]
    empty = d.hold(d.still(d.w, d.h, color="0x%02x%02x%02x@0" % tuple(rgb)))
    under = d.then_two(empty, cast, lambda i: off[i][0], lambda i: off[i][1])
    d.run(d.then_two(under, top), dst)


@draws("whip")
def whip(d, src, dst):
    ax, ay = dict(right=(1, 0), left=(-1, 0), down=(0, 1), up=(0, -1))[d.q[0]["way"]]
    first = d.q[0]["when"] == "in"

    def off(q, v):
        return q["distance"] / 100 * d.s * (1 - min(1, max(0, v / q["time"]))) ** 3

    def way(part, i):
        """Where the picture is, and how far it moves while this frame is open."""
        q, s = part.q[i], part.t[i] if first else part.len - part.t[i]
        return off(q, s), min(.2 * d.s, (off(q, s) - off(q, s + 1 / 30)) * q["blur"] / 100)

    def fast(part, a, b):
        ways = [way(part, i) for i in range(part.n)]

        def place(one, out, k, step):
            def go(i):
                return ways[i][1] * k + (ways[i][0] if step == 1 else 0)
            return part.slide(one, out, lambda i: ax * go(i), lambda i: ay * go(i))
        part.smear(a, b, 2, place)
    moving = [way(d, i)[0] > 0 for i in range(d.n)]
    if all(moving):
        fast(d, src, dst)
    elif not any(moving):
        d.run(src, dst)
    else:
        cuts = [0] + [i for i in range(1, d.n) if moving[i] != moving[i - 1]] + [d.n]
        d.pieces(src, dst, [(a, b, fast if moving[a] else None) for a, b in zip(cuts, cuts[1:])])
