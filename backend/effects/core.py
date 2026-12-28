"""Shake, glow, crash zoom, glitch and flash in the export."""
from __future__ import annotations

import math

from ..edit.anim import ease
from .export import draws, num, track
from .stack import PRIME, hashed, noise


def shake_zoom(q, w, h):
    return 1 + 2 * q["amount"] / 100 * max(q["wx"] / 100, q["wy"] / 100 * w / h) + abs(math.sin(math.radians(q["rotation"]))) * max(w / h, h / w)


@draws("shake")
def shake(d, src, dst):
    edge = d.q[0]["edge"]

    def pose(i):
        q, t = d.q[i], d.t[i]
        level = min(min(1, max(0, t / q["attack"])) if q["attack"] > 0 else 1, min(1, max(0, (d.len - t) / q["decay"])) if q["decay"] > 0 else 1)
        x, y, turn = (noise(t * q["rate"], d.seed * 4 + k) * level for k in range(3))
        return (shake_zoom(q, d.w, d.h) if edge == "zoom" else 1, x * q["amount"] / 100 * q["wx"] / 100 * d.w, y * q["amount"] / 100 * q["wy"] / 100 * d.w,
                turn * math.radians(q["rotation"]), .5, .5)
    d.camera(src, dst, pose, "mirror" if edge == "mirror" else "open", jumpy=True)


def crash_at(q, t):
    whole = max(.01, q["time"])
    up = whole * .6
    if t <= 0:
        return 1.
    if t < up:
        return 1 + (q["peak"] - 100) / 100 * ease(q["ease"], t / up)
    if t < whole:
        return (q["peak"] + (q["settle"] - q["peak"]) * ease("inOut", (t - up) / (whole - up))) / 100
    return q["settle"] / 100


@draws("crash")
def crash(d, src, dst):
    copies = 10

    def back(i):
        return d.q[i]["blur"] / 100 / 30

    def moving(i):
        return back(i) > 0 and abs(crash_at(d.q[i], d.t[i]) - crash_at(d.q[i], d.t[i] - back(i))) > .002

    def at(part, late):
        return lambda i: (crash_at(part.q[i], part.t[i] - part.q[i]["blur"] / 100 / 30 * late), 0, 0, 0, part.q[i]["px"] / 100, part.q[i]["py"] / 100)

    def sharp(part, a, b):
        part.camera(a, b, at(part, 0))

    def smeared(part, a, b):
        ends = []
        for k, label in enumerate(part.fork(a, copies)):
            out = part.label()
            part.camera(label, out, at(part, k / copies))
            ends.append(out)
        part.run(ends, b, "mix=inputs=%d" % copies)
    parts, i = [], 0
    while i < d.n:
        j, kind = i, moving(i)
        while j < d.n and moving(j) == kind:
            j += 1
        parts.append((i, j, smeared if kind else sharp))
        i = j
    if len(parts) == 1:
        parts[0][2](d, src, dst)
    else:
        d.pieces(src, dst, parts)


@draws("glow")
def glow(d, src, dst):
    top = max(q["intensity"] for q in d.q)
    if top <= 0:
        d.run(src, dst)
        return
    w, h = max(1, round(d.w / 4)), max(1, round(d.h / 4))
    base, copy = d.fork(d.then(src, "premultiply=inplace=1"), 2)
    small = d.then(copy, "scale=%d:%d:flags=area" % (w, h), "unpremultiply=inplace=1")
    colors, light = d.fork(small, 2)
    # How bright a pixel is becomes how much of it glows. Both pictures have plain (not multiplied) colors here:
    # FFmpeg converts one of two inputs by itself when they differ.

    def part(i):
        lo, wide = d.q[i]["threshold"] - d.q[i]["knee"], max(.001, 2 * d.q[i]["knee"])
        return "(val-%s)*%s+0.5" % (num(255 * lo), num(1 / wide))
    light = d.then(light, "colorchannelmixer=ar=.2126:ag=.7152:ab=.0722:aa=0", d.live("lutrgb", "r=255:g=255:b=255", a=part))
    tint = d.q[0]["tint"]
    if tint:
        rgb = d.color(tint)
        colors = d.then(colors, "colorchannelmixer=" + ":".join("%s%s=%s" % (p, c, num(rgb[k] / 255 * v)) for k, p in enumerate("rgb") for c, v in (("r", .2126), ("g", .7152), ("b", .0722))))
    bright = d.then(d.then_mode([colors, light], "multiply"), "premultiply=inplace=1")
    halo = d.then(bright, d.live("gblur", "steps=3", sigma=lambda i: num(max(0., d.q[i]["radius"] / 100 * d.s / 4))), "scale=%d:%d:flags=bilinear" % (d.w, d.h))
    passes = []
    for mode, share in (("screen", lambda i: d.q[i]["protect"] / 100), ("addition", lambda i: 1 - d.q[i]["protect"] / 100)):
        most = max(d.q[i]["intensity"] * share(i) for i in range(d.n))
        for k in range(math.ceil(most - .001)):
            passes.append((mode, lambda i, k=k, share=share: min(1., max(0., d.q[i]["intensity"] * share(i) - k))))
    halos = d.fork(halo, len(passes)) if len(passes) > 1 else [halo]
    for (mode, amount), one in zip(passes, halos):
        one = d.then(one, d.levels(amount, alpha=amount))
        base = d.then_mode([base, one], mode)
    d.run(base, dst, "unpremultiply=inplace=1")


@draws("flash")
def flash(d, src, dst):
    def alpha(i):
        q, t = d.q[i], d.t[i]
        calm = q["calm"] == "on"
        fall = max(.4, q["decay"]) if calm else q["decay"]
        if q["repeat"] > 0 and not calm:
            t %= q["repeat"]
        f = 1 - t / fall
        return min(q["strength"], q["cap"], 30 if calm else 100) / 100 * f * f if f > 0 else 0.
    d.run(src, dst, d.wash(d.q[0]["color"], alpha))


def shifted(d, src, dst, dx, dy):
    """The three colors apart: red one way, blue the other. dx, dy: whole pixels by frame."""
    if not any(dx(i) or dy(i) for i in range(d.n)):
        d.run(src, dst)
        return
    ends = []
    for channel, way, label in zip("rgb", (1, 0, -1), d.fork(d.then(src, "premultiply=inplace=1"), 3)):
        only = "colorchannelmixer=" + ":".join("%s%s=%d" % (c, c, c == channel) for c in "rgb")
        moves = [only]
        if way:
            # One filter moves up to 255 pixels.
            reach = max(max(abs(dx(i)), abs(dy(i))) for i in range(d.n))
            for k in range(math.ceil(reach / 255)):
                def step(value, k=k, way=way):
                    def text(i):
                        v = value(i) * way
                        return str(int(math.copysign(min(255, max(0, abs(v) - 255 * k)), v)))
                    return text
                moves.append(d.live("rgbashift", "edge=smear", **{c + a: step(v) for c in "rgba" for a, v in (("h", dx), ("v", dy))}))
        ends.append(d.then(label, *moves))
    d.run(d.then_mode([d.then_mode(ends[:2], "addition"), ends[2]], "addition"), dst, "unpremultiply=inplace=1")


@draws("glitch")
def glitch(d, src, dst):
    tick = [math.floor(t * q["rate"]) for t, q in zip(d.t, d.q)]
    live = [not (q["time"] > 0 and t >= q["time"] or hashed(k, d.seed) >= q["chance"] / 100) for q, t, k in zip(d.q, d.t, tick)]
    counts = [math.floor(q["bands"] + .5) if on else 0 for q, on in zip(d.q, live)]
    if any(counts) and any(q["shift"] for q in d.q):
        # How far each row moves: a picture two pixels wide, worked out per row, then looked up by remap.
        def picks(j):
            chain = "st(1,mod((ld(0)*1009+%d)*7919+%d,%d));" % (j, (d.seed + 1) * 104729 + 17, PRIME)
            return chain + "st(1,mod(ld(1)*ld(1)+ld(1)*31+7,%d));st(1,mod(ld(1)*ld(1)+ld(1)*17+3,%d)/%d);" % (PRIME, PRIME, PRIME)
        bands = ""
        for i in range(max(counts)):
            bands += "if(lt(%d,ld(3))," % i + picks(i * 3 + 1) + "st(4,max(1,floor((0.02+0.08*ld(1))*H+0.5)));" + picks(i * 3) + "st(5,floor(ld(1)*(H-ld(4))));"
            bands += "if(gte(Y,ld(5))*lt(Y,ld(5)+ld(4))," + picks(i * 3 + 2) + "st(6,floor((ld(1)*2-1)*ld(2)+0.5)),0),0);"
        rows = "st(0,floor(%s+0.5));st(3,floor(%s+0.5));st(2,%s);st(6,0);%s%d-ld(6)" % (track(tick, "N"), track(counts, "N", .1), track([q["shift"] / 100 * d.w for q in d.q], "N"), bands, d.w)
        moves, across, down = d.label(), d.label(), d.label()
        fps = str(d.ctx.fps)
        d.graph.append("color=c=black:s=2x%d:r=%s:d=%s,trim=end_frame=%d,format=gray16le,geq=lum='%s',scale=%d:%d:flags=neighbor,format=gray16le,setpts=(N+%d)/(%s*TB)[%s]" % (
            d.h, fps, num((d.n + 1) / float(d.ctx.fps)), d.n, rows, d.w, d.h, d.first, fps, moves))
        for label, value in ((across, "X"), (down, "Y")):
            d.graph.append("color=c=black:s=%dx%d:r=%s:d=1,trim=end_frame=1,format=gray16le,geq=lum='%s'[%s]" % (d.w, d.h, fps, value, label))
        across = d.run([moves, across], d.label(), "blend=all_mode=addition")
        wide = d.run(d.fork(src, 3), d.label(), "hstack=inputs=3")
        src = d.run([wide, across, down], d.label(), "remap")
    shifted(d, src, dst, lambda i: math.floor(d.q[i]["split"] / 100 * d.w + .5) if live[i] else 0, lambda i: 0)
