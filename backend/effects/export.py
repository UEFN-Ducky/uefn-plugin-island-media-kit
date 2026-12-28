"""A clip's stack in the export: each effect drawn on the full frame, in order, like ui/effects-draw.js draws it.

The numbers of every frame are worked out here, with the preview's own rules, and handed to FFmpeg's compiled
filters as timed commands (sendcmd). Only small helper pictures use per-pixel expressions."""
from __future__ import annotations

from fractions import Fraction
import math
import re

from ..render import hooks
from . import stack
from .registry import BY

DRAW = {}


def draws(ident):
    def keep(fn):
        DRAW[ident] = fn
        return fn
    return keep


def refuse(message):
    from ..render.graph import UnsupportedComposition
    raise UnsupportedComposition(message)


def num(value):
    text = format(float(value), ".7g")
    return "0" if text in ("-0", "0") else text if "e" not in text else format(float(value), ".9f")


def track(values, var, tolerance=.004):
    """An expression over a frame counter that follows ``values`` within the tolerance, in straight pieces."""
    pieces, i, last = [], 0, len(values) - 1
    while i <= last:
        lo, hi, j = -math.inf, math.inf, i
        while j < last:
            step = j + 1 - i
            a, b = max(lo, (values[j + 1] - tolerance - values[i]) / step), min(hi, (values[j + 1] + tolerance - values[i]) / step)
            if a > b:
                break
            lo, hi, j = a, b, j + 1
        pieces.append((i, values[i], 0. if j == i or lo <= 0 <= hi else (lo + hi) / 2))
        i = j + 1

    def tree(a, b):
        if b - a == 1:
            at, value, slope = pieces[a]
            return num(value) if not slope else "(%s+%s*(%s-%d))" % (num(value), num(slope), var, at)
        mid = (a + b) // 2
        return "if(lt(%s,%d),%s,%s)" % (var, pieces[mid][0], tree(a, mid), tree(mid, b))
    return tree(0, len(pieces))


class Draw:
    """One effect over the frames it is on. q[i], t[i]: its settings and its own clock at frame i."""

    def __init__(self, graph, ctx, entry, ps, length, first):
        self.graph, self.ctx, self.entry, self.first = graph, ctx, entry, first
        self.w, self.h, self.s, self.n = ctx.w, ctx.h, min(ctx.w, ctx.h), len(ps)
        self.seed = stack.seed_of(entry)
        start, end = stack.span(entry, length)
        self.len = end - start
        self.t = [p - start for p in ps]
        moving = bool(entry.get("anim"))
        same = None if moving else stack.values(entry, ps[0])
        self.q = [stack.values(entry, p) if moving else same for p in ps]
        self.mix = [stack.mix_at(entry, p) for p in ps]

    # ---- building blocks ----
    def label(self):
        return self.ctx.label()

    def run(self, src, dst, *filters):
        """src, dst: one label or a list of them."""
        heads = "".join("[" + s + "]" for s in ([src] if isinstance(src, str) else src))
        ends = "".join("[" + s + "]" for s in ([dst] if isinstance(dst, str) else dst))
        self.graph.append(heads + (",".join(f for f in filters if f) or "null") + ends)
        return dst

    def then(self, src, *filters):
        return self.run(src, self.label(), *filters)

    def fork(self, src, count):
        return self.run(src, [self.label() for _ in range(count)], "split=%d" % count)

    def live(self, name, fixed="", **options):
        """A filter whose options change by frame: each is frame number -> text."""
        node, first, commands = name + "@" + self.label(), [], []
        rows = {key: [fn(i) for i in range(self.n)] for key, fn in options.items()}
        for key, row in rows.items():
            first.append(key + "='" + row[0] + "'")
        fps = float(self.ctx.fps)
        for i in range(1, self.n):
            changed = [node + " " + key + " " + row[i] for key, row in rows.items() if row[i] != row[i - 1]]
            if changed:
                commands.append(num_time(max(0., (self.first + i - .5) / fps)) + " " + ",".join(changed))
        text = node + "=" + ":".join(filter(None, (fixed, *first)))
        return "sendcmd=c='" + ";".join(commands) + "'," + text if commands else text

    def still(self, w, h, expression=None, color="black@0", alpha=None):
        """A picture of its own that stays: one frame, shown as long as it is needed."""
        out = self.label()
        draw = "" if expression is None and alpha is None else ",geq=r='%s':g='%s':b='%s':a='%s'" % (*(expression or ("r(X,Y)", "g(X,Y)", "b(X,Y)")), alpha or "255")
        self.graph.append("color=c=%s:s=%dx%d:r=%s:d=1,trim=end_frame=1,format=gbrap%s[%s]" % (color, w, h, self.ctx.fps, draw, out))
        return out

    def color(self, value):
        name = value[6:-1] if isinstance(value, str) and value.startswith("var(--") and value.endswith(")") else None
        if not self.ctx.colors:
            refuse("Capture version 1 render context before Appearance-dependent export.")
        if name not in self.ctx.colors:
            refuse("An effect uses the color %s, which the export does not know." % value)
        return self.ctx.colors[name][:3]

    def levels(self, gain, offset=lambda i: 0., alpha=None):
        """rgb * gain + offset (0..255), like a CSS filter: every step is rounded and held in range."""
        def text(i):
            g, o = gain(i), offset(i)
            return "val*" + num(g) + ("+" if o >= -.5 else "") + num(o + .5)
        options = dict(r=text, g=text, b=text)
        if alpha:
            options["a"] = lambda i: "val*" + num(alpha(i)) + "+0.5"
        return self.live("lutrgb", "", **options)

    def matrix(self, rows):
        """rows(i) -> nine factors for r, g and b, each from -2 to 2 (FFmpeg's own limits)."""
        names = ("rr", "rg", "rb", "gr", "gg", "gb", "br", "bg", "bb")
        return self.live("colorchannelmixer", "", **{name: (lambda i, k=k: num(rows(i)[k])) for k, name in enumerate(names)})

    def contrast(self, amount):
        return self.levels(amount, lambda i: 127.5 * (1 - amount(i)))

    def saturate(self, amount):
        top = max(amount(i) for i in range(self.n))
        steps = max(1, math.ceil(math.log2(top))) if top > 1 else 1

        def rows(i):
            s = amount(i) ** (1 / steps)
            return (.213 + .787 * s, .715 - .715 * s, .072 - .072 * s, .213 - .213 * s, .715 + .285 * s, .072 - .072 * s, .213 - .213 * s, .715 - .715 * s, .072 + .928 * s)
        return ",".join(self.matrix(rows) for _ in range(steps))

    def hue(self, degrees):
        def rows(i):
            c, s = math.cos(math.radians(degrees(i))), math.sin(math.radians(degrees(i)))
            return (.213 + c * .787 - s * .213, .715 - c * .715 - s * .715, .072 - c * .072 + s * .928, .213 - c * .213 + s * .143, .715 + c * .285 + s * .14, .072 - c * .072 - s * .283,
                    .213 - c * .213 - s * .787, .715 - c * .715 + s * .715, .072 + c * .928 + s * .072)
        return self.matrix(rows)

    def grayscale(self, amount):
        def rows(i):
            k = 1 - min(1, amount(i))
            return (.2126 + .7874 * k, .7152 - .7152 * k, .0722 - .0722 * k, .2126 - .2126 * k, .7152 + .2848 * k, .0722 - .0722 * k, .2126 - .2126 * k, .7152 - .7152 * k, .0722 + .9278 * k)
        return self.matrix(rows)

    def sepia(self, amount):
        def rows(i):
            k = 1 - min(1, amount(i))
            return (.393 + .607 * k, .769 - .769 * k, .189 - .189 * k, .349 - .349 * k, .686 + .314 * k, .168 - .168 * k, .272 - .272 * k, .534 - .534 * k, .131 + .869 * k)
        return self.matrix(rows)

    def wash(self, value, alpha):
        """One color over the picture where there is any."""
        rgb = self.color(value)

        def channel(k):
            def text(i):
                a = min(1., max(0., alpha(i)))
                return "val*" + num(1 - a) + "+" + num(rgb[k] * a + .5)
            return text
        return self.live("lutrgb", "", r=channel(0), g=channel(1), b=channel(2))

    def between(self, a, b, dst, amount, premultiplied=False):
        """a with ``amount`` of b."""
        if all(amount(i) >= 1 for i in range(self.n)):
            self.graph.append("[" + a + "]nullsink")
            return self.run(b, dst)
        if not premultiplied:
            a, b = self.then(a, "premultiply=inplace=1"), self.then(b, "premultiply=inplace=1")
        a = self.then(a, self.levels(lambda i: 1 - amount(i), alpha=lambda i: 1 - amount(i)))
        b = self.then(b, self.levels(amount, alpha=amount))
        return self.run([a, b], dst, "blend=all_mode=addition", "" if premultiplied else "unpremultiply=inplace=1")

    def then_mode(self, pair, mode):
        return self.run(pair, self.label(), "blend=all_mode=" + mode)

    def atop(self, src, dst, layers):
        """Pictures over src that never show where src has nothing. layers: (label, x(i), y(i))."""
        base, kept = self.fork(src, 2)
        shape = self.then(kept, "alphaextract")
        for picture, x, y in layers:
            base = self.then_two(base, picture, x, y)
        return self.run([base, shape], dst, "alphamerge")

    def then_two(self, base, picture, x=lambda i: 0, y=lambda i: 0):
        text = self.live("overlay", "format=auto:eof_action=repeat", x=lambda i: num(x(i)), y=lambda i: num(y(i)))
        # Commands ride on the picture below, frame by frame.
        if text.startswith("sendcmd="):
            command, text = text.rsplit(",overlay@", 1)
            base, text = self.then(base, command), "overlay@" + text
        return self.run([base, picture], self.label(), text)

    def gauss(self, radius, fixed="steps=3"):
        """FFmpeg's own blur with a radius that may change. It keeps the up-and-down one of its first frame unless told."""
        def text(i):
            return num(radius(i) if radius(i) >= .05 else 0)
        return self.live("gblur", fixed, sigma=text, sigmaV=text)

    def blur(self, src, dst, radius):
        """The blur of a canvas (radius in pixels); the edge pixels go on past the frame."""
        if not any(radius(i) >= .05 for i in range(self.n)):
            return self.run(src, dst)
        return self.run(src, dst, "premultiply=inplace=1", self.gauss(radius), "unpremultiply=inplace=1")

    # ---- numbers inside expressions; N counts this effect's frames from 0 ----
    def constant(self, key):
        return all(q[key] == self.q[0][key] for q in self.q)

    def vary(self, value, tolerance=1e-4):
        """value(i) as text: a number, or something that follows it by frame."""
        row = [float(value(i)) for i in range(self.n)]
        return num(row[0]) if all(v == row[0] for v in row) else "(" + track(row, "N", tolerance) + ")"

    def clock(self):
        return "(%r+N/(%s))" % (float(self.t[0]), self.ctx.fps) if self.n > 1 else repr(float(self.t[0]))

    def moved(self, key, scale=1.):
        """The clock times a setting that is a speed."""
        return "(%s*%s)" % (self.clock(), num(self.q[0][key] * scale)) if self.constant(key) else self.vary(lambda i: self.t[i] * self.q[i][key] * scale)

    def ticks(self, key):
        """How often something that changes that many times a second has changed."""
        return "floor(%s*%s+0.000001)" % (self.clock(), num(self.q[0][key])) if self.constant(key) else "floor(%s+0.5)" % self.vary(lambda i: self.tick(i, key), .01)

    def tick(self, i, key):
        return math.floor(self.t[i] * self.q[i][key] + 1e-6)

    # ---- pictures worked out per pixel ----
    def moment(self):
        return "setpts=(N+%d)/(%s*TB)" % (self.first, self.ctx.fps)

    def hold(self, picture):
        """One still picture as a stream of its own, a frame for each frame of the effect."""
        return self.then(picture, "loop=loop=-1:size=1:start=0", self.moment(), "trim=end_frame=%d" % self.n)

    def paint(self, w, h, form, before="", source=None, **planes):
        """A w x h picture from expressions; it is a stream only when one of them speaks of N."""
        moving = self.n > 1 and any(re.search(r"\bN\b", text) for text in planes.values())
        out, fps = self.label(), self.ctx.fps
        self.graph.append("%sr=%s:d=%s,trim=end_frame=%d,format=%s,geq=%s%s%s[%s]" % (
            source or "color=c=black:s=%dx%d:" % (w, h), fps, num((self.n + 1) / float(fps)) if moving else "1", self.n if moving else 1, form,
            ":".join("%s='%s'" % item for item in planes.items()), before and "," + before, "," + self.moment() if moving else "", out))
        return out

    def grade(self, src, dst, body):
        """A new color for each color. body: statements that turn ld(0), ld(1), ld(2) (red, green, blue, 0..1) into the new ones."""
        head = "st(0,r(X,Y)/255);st(1,g(X,Y)/255);st(2,b(X,Y)/255);" + body
        # haldclut swaps the channels of planar pictures, so both go in packed (bgra: the graph turns rgba into planar).
        table = self.paint(0, 0, "gbrap", "format=bgra", source="haldclutsrc=level=8:", **{c: head + "clip(ld(%d)*255+0.5,0,255)" % k for k, c in enumerate("rgb")}, a="255")
        return self.run([self.then(src, "format=bgra"), table], dst, "haldclut", "format=gbrap")

    def field(self, red, green=None, blue=None, alpha="0", body=""):
        """Light or a mask over the frame, each 0..1. body: statements over ld(0), ld(1), the place in pixels. One that
        moves is worked out at a quarter of the size: these are soft shapes."""
        planes = dict(r=red, g=green or red, b=blue or red, a=alpha)
        moving = self.n > 1 and any(re.search(r"\bN\b", t) for t in (body, *planes.values()))
        w, h = (math.ceil(self.w / 4) + 2, math.ceil(self.h / 4) + 2) if moving else (self.w, self.h)
        head = ("st(0,(X-0.5)*4);st(1,(Y-0.5)*4);" if moving else "st(0,X+0.5);st(1,Y+0.5);") + body
        return self.paint(w, h, "gbrap", "scale=%d:%d:flags=bilinear,crop=%d:%d:4:4:exact=1" % (w * 4, h * 4, self.w, self.h) if moving else "",
                          **{k: head + "clip((%s)*255+0.5,0,255)" % v for k, v in planes.items()})

    def light(self, src, dst, red, green, blue, body=""):
        """Light on top, the way a projector adds it."""
        return self.run([src, self.field(red, green, blue, body=body)], dst, "blend=all_mode=screen")

    def warp(self, src, dst, body):
        """Each pixel from another place. body: statements over ld(0), ld(1), the place in pixels, that leave the place to
        take in ld(2), ld(3). Past the edges the picture goes on mirrored."""
        moving = self.n > 1 and bool(re.search(r"\bN\b", body))
        w, h = (math.ceil(self.w / 4) + 2, math.ceil(self.h / 4) + 2) if moving else (self.w, self.h)
        fine = min(8, 65535 // (2 * max(self.w, self.h)))
        head = ("st(0,(X-0.5)*4);st(1,(Y-0.5)*4);" if moving else "st(0,X+0.5);st(1,Y+0.5);") + body
        maps = []
        for k, size in ((2, self.w), (3, self.h)):
            # The source is doubled, so a place counts to half a pixel.
            place = "st(%d,mod(abs(ld(%d)),%d));clip(min(ld(%d),%d-ld(%d))*%d,0,%d)" % (k, k, 2 * size, k, 2 * size, k, 2 * fine, 2 * size * fine - 1)
            after = "scale=%d:%d:flags=bilinear,format=gray16le,crop=%d:%d:4:4:exact=1," % (w * 4, h * 4, self.w, self.h) if moving else ""
            maps.append(self.paint(w, h, "gray16le", after + "lut=y='val/%d'" % fine, lum=head + place))
        double = self.then(src, "premultiply=inplace=1", "scale=%d:%d:flags=bilinear" % (2 * self.w, 2 * self.h))
        return self.run([double, *maps], dst, "remap", "unpremultiply=inplace=1")

    def across(self, src, dst, offset, grid=None, cell=(1, 1), wrap=False):
        """Rows or blocks moved sideways by whole pixels. offset: an expression over a grid of cells (X, Y), or a
        picture (gray16) that already holds the frame's width plus the offset."""
        w, h = self.w, self.h
        if grid:
            offset = self.paint(*grid, "gray16le", "scale=%d:%d:flags=neighbor,format=gray16le,crop=%d:%d:0:0:exact=1" % (grid[0] * cell[0], grid[1] * cell[1], w, h), lum=offset)
        across, down = (self.paint(w, h, "gray16le", lum=axis) for axis in "XY")
        places = self.then_mode([offset, across], "addition")
        wide = self.run(self.fork(src, 3), self.label(), "hstack=inputs=3") if wrap else self.then(src, "pad=%d:%d:%d:0:color=black@0" % (3 * w, h, w), "fillborders=left=%d:right=%d:mode=smear" % (w, w))
        return self.run([wide, places, down], dst, "remap")

    def choose(self, a, b, mask, dst):
        """a where the mask is dark, b where it is bright."""
        a, b = self.then(a, "premultiply=inplace=1"), self.then(b, "premultiply=inplace=1")
        return self.run([a, b, mask], dst, "maskedmerge", "unpremultiply=inplace=1")

    # ---- moved copies ----
    def around(self, reach):
        """Room for ``reach`` pixels past the edges, filled with the mirrored picture."""
        pad = min(2 * math.ceil((reach + 2) / 2), (min(self.w, self.h) - 2) // 2 * 2)
        return pad, "pad=%d:%d:%d:%d:color=black@0,fillborders=%d:%d:%d:%d:mode=reflect" % (self.w + 2 * pad, self.h + 2 * pad, pad, pad, pad, pad, pad, pad)

    def slide(self, src, dst, dx, dy):
        """Moved by whole pixels, mirrored past the edges."""
        steps = [(math.floor(dx(i) + .5), math.floor(dy(i) + .5)) for i in range(self.n)]
        reach = max(max(abs(x), abs(y)) for x, y in steps)
        if not reach:
            return self.run(src, dst)
        pad, room = self.around(reach)
        return self.run(src, dst, room, self.live("crop", "w=%d:h=%d:exact=1" % (self.w, self.h), x=lambda i: str(pad - steps[i][0]), y=lambda i: str(pad - steps[i][1])))

    def smear(self, src, dst, passes, place):
        """The mean of 4 copies, and again of what came out. place(src, dst, part, step): part from -.5 to .5."""
        src = self.then(src, "premultiply=inplace=1")
        for step in range(1, passes + 1):
            copies = [place(one, self.label(), (k - 1.5) / 4 ** step, step) for k, one in enumerate(self.fork(src, 4))]
            src = self.then(copies, "mix=inputs=4")
        return self.run(src, dst, "unpremultiply=inplace=1")

    def camera(self, src, dst, pose, edge="open", jumpy=False, plain=False):
        """pose(i) -> zoom, dx, dy, turn (radians), focus x, focus y (parts of the frame). Sampled between pixels.
        plain: the colors are multiplied by alpha already.
        Every value that changes makes v360 work out its table again, so the zoom is one value, and ``jumpy`` moves
        (a shake) go by whole pixels with a crop."""
        W, H, pad, around = self.w, self.h, 0, ""
        poses = [pose(i) for i in range(self.n)]
        if edge == "mirror":
            reach = max(max(abs(p[1]), abs(p[2])) + abs(math.sin(p[3])) * max(W, H) for p in poses)
            pad, around = self.around(reach)
        w, h = W + 2 * pad, H + 2 * pad
        unit = max(w, h) / 2
        steps = [(math.floor(p[1] + .5), math.floor(p[2] + .5)) if jumpy else (0, 0) for p in poses]
        over = max(max(abs(x), abs(y)) for x, y in steps)
        if jumpy:
            poses = [(p[0], 0, 0, *p[3:]) for p in poses]
        out_w, out_h = W + 2 * over, H + 2 * over

        def angle(size, zoom=1.):
            return num9(math.degrees(2 * math.atan(size / 2 / unit / zoom)))
        shift = []
        for z, dx, dy, turn, fx, fy in poses:
            x, y = (fx - .5) * W, (fy - .5) * H
            c, s = math.cos(turn), math.sin(turn)
            shift.append(((c * x - s * y - (x + dx) / z) / unit, (s * x + c * y - (y + dy) / z) / unit))
        view = self.live("v360", "input=flat:output=flat:interp=line:reset_rot=1:w=%d:h=%d:ih_fov=%s:iv_fov=%s" % (out_w, out_h, angle(w), angle(h)),
                         d_fov=lambda i: angle(math.hypot(out_w, out_h), poses[i][0]),
                         h_offset=lambda i: num9(shift[i][0]), v_offset=lambda i: num9(shift[i][1]), roll=lambda i: num9(-math.degrees(poses[i][3])))
        moved = self.live("crop", "w=%d:h=%d:exact=1" % (W, H), x=lambda i: str(over - steps[i][0]), y=lambda i: str(over - steps[i][1])) if over else ""
        return self.run(src, dst, "" if plain else "premultiply=inplace=1", around, view, moved, "" if plain else "unpremultiply=inplace=1")

    def pieces(self, src, dst, parts):
        """parts: (from frame, to frame, draw(d, src, dst) or None to leave it). Each piece starts its clock at 0."""
        parts = [p for p in parts if p[1] > p[0]]
        ends = []
        for label, (a, b, fn) in zip(self.fork(src, len(parts)), parts):
            cut = self.then(label, "trim=start_frame=%d:end_frame=%d" % (a, b), "setpts=PTS-STARTPTS")
            if fn:
                part = self.part(a, b)
                out = self.label()
                fn(part, cut, out)
                cut = out
            ends.append(cut)
        tick = "(" + str(self.ctx.fps) + "*TB)"
        return self.run(ends, dst, "concat=n=%d:v=1:a=0" % len(ends), "setpts=(N+%d)/%s" % (self.first, tick))

    def part(self, a, b):
        other = Draw.__new__(Draw)
        other.__dict__.update(self.__dict__)
        other.first, other.n = 0, b - a
        other.t, other.q, other.mix = self.t[a:b], self.q[a:b], self.mix[a:b]
        return other


def num9(value):
    return format(float(value), ".9f")


def num_time(value):
    return format(value, ".5f")


def _frames(clip, ctx):
    """The clip seconds of every exported frame, and the number of the first one."""
    length = hooks.clip_length(clip)
    if ctx.held:
        return [ctx.local], 0, length
    fps, start = Fraction(ctx.fps), float(clip["start"])
    a, b = max(ctx.origin, start), min(ctx.origin + ctx.extent, start + length)
    first, last = (math.ceil(Fraction(str(v - ctx.origin)) * fps) for v in (a, b))
    return [float(Fraction(first + i) / fps) + ctx.origin - start for i in range(max(1, last - first))], first, length


def _entry(entry, ps, first, length):
    ident = entry["id"]
    lo, hi = stack.span(entry, length)
    on = [i for i, p in enumerate(ps) if lo <= p < hi]
    if not on or all(stack.mix_at(entry, ps[i]) <= 0 for i in on):
        return None

    def one(d, src, dst):
        if all(m >= 1 for m in d.mix):
            DRAW[ident](d, src, dst)
            return
        before, work = d.fork(src, 2)
        after = d.label()
        DRAW[ident](d, work, after)
        d.between(before, after, dst, lambda i: d.mix[i])

    def wire(graph, src, dst, ctx):
        whole = len(on) == len(ps)
        d = Draw(graph, ctx, entry, ps, length, first)
        if whole:
            one(d, src, dst)
        else:
            d.pieces(src, dst, [(0, on[0], None), (on[0], on[-1] + 1, one), (on[-1] + 1, len(ps), None)])
    return wire


def layers(clip, ctx):
    """The "placed" hook: one branch per effect that shows in this export."""
    ps, first, length = _frames(clip, ctx)
    out = []
    for entry in clip.get("fx") or []:
        if entry.get("on") is False:
            continue
        ident = entry.get("id")
        if ident not in BY or ident not in DRAW:
            refuse("This version can't export the effect %s. Update Island Media Kit, or turn the effect off." % (BY[ident]["label"] if ident in BY else ident))
        wire = _entry(entry, ps, first, length)
        if wire:
            out.append(lambda graph, src, dst, wire=wire: wire(graph, src, dst, ctx))
    return out


def install():
    from . import core, library  # noqa: F401  they fill DRAW
    hooks.layer("placed", layers, match=lambda c: bool(c.get("fx")))
