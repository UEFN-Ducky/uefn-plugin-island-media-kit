"""The effects every clip could have before stacks, now with settings."""
from __future__ import annotations

import math

from ..core import shifted
from ..export import draws, num
from ..stack import PRIME, hashed


@draws("slow")
def slow(d, src, dst):
    def pose(i):
        q, s = d.q[i], d.q[i]["speed"] / 100
        return 1 + abs(s) * (d.len - d.t[i] if s < 0 else d.t[i]), 0, 0, 0, q["px"] / 100, q["py"] / 100
    d.camera(src, dst, pose)


@draws("pan")
def pan(d, src, dst):
    ax, ay = dict(left=(-1, 0), right=(1, 0), up=(0, -1), down=(0, 1))[d.q[0]["way"]]

    def pose(i):
        k = d.q[i]["travel"] / 200 * (1 - 2 * min(1, max(0, d.t[i] / max(.001, d.len))))
        return d.q[i]["zoom"] / 100, -ax * k * d.w, -ay * k * d.h, 0, .5, .5
    d.camera(src, dst, pose)


@draws("punch")
def punch(d, src, dst):
    def pose(i):
        q = d.q[i]
        return 1 + q["amount"] / 100 * max(0, 1 - (d.t[i] % q["every"]) / q["fall"]), 0, 0, 0, q["px"] / 100, q["py"] / 100
    d.camera(src, dst, pose)


@draws("strobe")
def strobe(d, src, dst):
    d.run(src, dst, d.levels(lambda i: 1 + d.q[i]["strength"] / 100 if (d.t[i] * d.q[i]["rate"]) % 1 < d.q[i]["duty"] / 100 else 1))


@draws("pulse")
def pulse(d, src, dst):
    d.run(src, dst, d.levels(lambda i: 1 + d.q[i]["strength"] / 100 * max(0, math.sin(d.t[i] * d.q[i]["rate"] * math.tau))))


def shade(d, src, dst, color, amount, size):
    """Darker (or any color) towards the corners."""
    if not any(amount(i) > 0 for i in range(d.n)):
        d.run(src, dst)
        return
    rgb, inner = d.color(color), d.s * size / 100
    outer = max(math.hypot(d.w, d.h) / 2, inner + 1)
    fixed = amount(0) if all(amount(i) == amount(0) for i in range(d.n)) else None
    picture = d.still(d.w, d.h, [str(int(v)) for v in rgb], alpha="255*%s*min(1,max(0,(hypot(X+0.5-W/2,Y+0.5-H/2)-%s)/%s))" % (num(1 if fixed is None else fixed), num(inner), num(outer - inner)))
    if fixed is not None:
        d.atop(src, dst, [(picture, lambda i: 0, lambda i: 0)])
        return
    before, work = d.fork(src, 2)
    d.between(before, d.atop(work, d.label(), [(picture, lambda i: 0, lambda i: 0)]), dst, amount)


@draws("vignette")
def vignette(d, src, dst):
    shade(d, src, dst, d.q[0]["color"], lambda i: d.q[i]["amount"] / 100, d.q[0]["size"])


@draws("bw")
def bw(d, src, dst):
    d.run(src, dst, d.grayscale(lambda i: d.q[i]["amount"] / 100), d.contrast(lambda i: d.q[i]["contrast"] / 100))


@draws("filmic")
def filmic(d, src, dst):
    graded = d.then(src, d.sepia(lambda i: d.q[i]["warmth"] / 100), d.contrast(lambda i: d.q[i]["contrast"] / 100))
    shade(d, graded, dst, "var(--bg)", lambda i: d.q[i]["vignette"] / 100, 30)


@draws("vapor")
def vapor(d, src, dst):
    d.run(src, dst, d.hue(lambda i: d.q[i]["hue"]), d.saturate(lambda i: d.q[i]["saturation"] / 100), d.wash(d.q[0]["tint"], lambda i: d.q[i]["strength"] / 100))


@draws("shift")
def shift(d, src, dst):
    d.run(src, dst, d.hue(lambda i: d.q[i]["from"] + d.q[i]["speed"] * d.t[i]))


@draws("comic")
def comic(d, src, dst):
    d.run(src, dst, d.contrast(lambda i: d.q[i]["contrast"] / 100), d.saturate(lambda i: d.q[i]["saturation"] / 100))


@draws("blur")
def blur(d, src, dst):
    d.blur(src, dst, lambda i: d.q[i]["radius"] / 100 * d.s)


@draws("blurIn")
def blur_in(d, src, dst):
    d.blur(src, dst, lambda i: d.q[i]["radius"] / 100 * d.s * max(0, 1 - d.t[i] / d.q[i]["time"]))


@draws("pixelate")
def pixelate(d, src, dst):
    def count(side):
        return lambda i: str(max(1, math.floor(side / max(1, d.q[i]["size"] / 100 * d.w) + .5)))
    d.run(src, dst, "premultiply=inplace=1", d.live("scale", "flags=area", w=count(d.w), h=count(d.h)), "scale=%d:%d:flags=neighbor" % (d.w, d.h), "unpremultiply=inplace=1")


def specks(d, src, dst, strength, size, steps):
    """Grey noise over the picture, another part of the sheet at each step. size: % of the short edge."""
    z = max(1., size / 100 * d.s)
    w, h = math.ceil(d.w / z) + 257, math.ceil(d.h / z) + 257
    # One sheet of specks that repeats every 256, drawn once and moved about.
    speck = "st(0,mod((mod(X,256)+mod(Y,256)*256)*7919+%d,%d));st(0,mod(ld(0)*ld(0)+ld(0)*31+7,%d));floor(mod(ld(0)*ld(0)+ld(0)*17+3,%d)/%d*256)" % (77 * 104729 + 17, PRIME, PRIME, PRIME, PRIME)
    picture, sheet, fps = d.still(w, h, [speck, speck, speck]), d.label(), str(d.ctx.fps)

    def at(k):
        return lambda i: str(math.floor(math.floor(hashed(steps[i] * 2 + k, d.seed) * 256) * z + .5))
    d.run(picture, sheet, "scale=%d:%d:flags=bilinear" % (max(d.w, round(w * z)), max(d.h, round(h * z))), "loop=loop=-1:size=1:start=0", "setpts=(N+%d)/(%s*TB)" % (d.first, fps), "trim=end_frame=%d" % d.n,
          d.live("crop", "w=%d:h=%d:exact=1" % (d.w, d.h), x=at(0), y=at(1)), d.levels(strength, alpha=lambda i: 0))
    d.run([d.then(src, d.levels(lambda i: 1 - strength(i))), sheet], dst, "blend=all_mode=addition")


@draws("grain")
def grain(d, src, dst):
    specks(d, src, dst, lambda i: d.q[i]["strength"] / 100, d.q[0]["size"], [math.floor(t * q["rate"]) for t, q in zip(d.t, d.q)])


@draws("vhs")
def vhs(d, src, dst):
    graded = d.then(src, d.saturate(lambda i: d.q[i]["saturation"] / 100), d.contrast(lambda i: d.q[i]["contrast"] / 100))
    gap = max(2, d.q[0]["gap"] / 100 * d.h)

    def faded(picture_alpha, strength, label, layers):
        """Drawn once at a fixed strength; a strength with keyframes is mixed in by frame."""
        if not any(strength(i) > 0 for i in range(d.n)):
            return label
        fixed = strength(0) if all(strength(i) == strength(0) for i in range(d.n)) else None
        made = layers(picture_alpha * (1 if fixed is None else fixed))
        if fixed is not None:
            return d.atop(label, d.label(), made)
        before, work = d.fork(label, 2)
        return d.between(before, d.atop(work, d.label(), made), d.label(), strength)

    def lines(alpha):
        # How much of a row a line covers: the canvas draws lines between pixels too.
        cover = "(floor((Y+1)/{g})*{h}+min(mod(Y+1,{g}),{h})-floor(Y/{g})*{h}-min(mod(Y,{g}),{h}))".format(g=num(gap), h=num(gap / 2))
        thin = d.still(2, d.h, [str(int(v)) for v in d.color("var(--bg)")], alpha="255*%s*%s" % (num(alpha), cover))
        return [(d.then(thin, "scale=%d:%d:flags=neighbor" % (d.w, d.h)), lambda i: 0, lambda i: 0)]

    def band(alpha):
        tall = max(1, round(d.q[0]["tall"] / 100 * d.h))
        rgb = d.color("var(--fg-inverse)")
        one, two = d.fork(d.still(d.w, tall, [str(int(v)) for v in rgb], alpha=num(255 * alpha)), 2)
        places = [math.floor((d.t[i] * d.q[i]["roll"]) % 1 * d.h + .5) for i in range(d.n)]
        return [(one, lambda i: 0, lambda i: places[i]), (two, lambda i: 0, lambda i: places[i] - d.h)]
    lined = faded(1, lambda i: d.q[i]["lines"] / 100, graded, lines)
    d.run(faded(1, lambda i: d.q[i]["band"] / 100, lined, band), dst)


@draws("letterbox")
def letterbox(d, src, dst):
    rgb = "0x" + "".join("%02x" % int(v) for v in d.color(d.q[0]["color"]))
    bars = [math.floor(q["size"] / 100 * d.h + .5) for q in d.q]
    one, two = d.fork(d.still(d.w, d.h, color=rgb), 2)
    d.run(d.then_two(d.then_two(src, one, y=lambda i: bars[i] - d.h), two, y=lambda i: d.h - bars[i]), dst)


@draws("chroma")
def chroma(d, src, dst):
    def move(turn):
        return lambda i: math.floor(turn(math.radians(d.q[i]["angle"])) * d.q[i]["shift"] / 100 * d.w + .5)
    shifted(d, src, dst, move(math.cos), move(math.sin))


@draws("mirror")
def mirror(d, src, dst):
    side = d.q[0]["side"]
    wide = side in ("left", "right")
    half = "crop=iw/2:ih:%s:0" % ("0" if side == "left" else "iw/2") if wide else "crop=iw:ih/2:0:%s" % ("0" if side == "top" else "ih/2")
    kept, turned = d.fork(d.then(src, half), 2)
    turned = d.then(turned, "hflip" if wide else "vflip")
    d.run([kept, turned] if side in ("left", "top") else [turned, kept], dst, "hstack" if wide else "vstack")
