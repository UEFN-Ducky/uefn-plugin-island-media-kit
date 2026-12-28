"""Tracking: something in the picture followed over time, and what sticks to it.

``clip.tracked`` = {items, follow, zoom}  (``clip.track`` is the timeline track a clip lies on)
  items   on the clip whose picture is tracked: [{id, name, kind: point|area, keys: [[t, x, y, w, h]], lost: [[a, b]],
          fixes: [t]}]. t is SOURCE seconds; x, y (centre), w, h are shares of the picture. A trim, a split or another
          speed therefore keeps every correction. ``lost`` are the stretches where the target was not seen.
  follow  on any clip that sticks to an item: {clip, item, at: [x, y], lost: hide|hold}. ``at`` is where the target was
          in the finished frame (0..1) when it was attached: the clip moves by how far the target went from there.
  zoom    {item, amount}: the clip is enlarged and keeps the target in the middle.
Masks follow an item with their own ``follow`` (shapes.py).

The tracker compares a small grey patch by normalised correlation; plain Python over frames from FFmpeg."""
from __future__ import annotations

import bisect
import math
import operator
import subprocess
from fractions import Fraction

from ..edit import anim as motion
from ..render import hooks
from ..render.runtime import _NO_WINDOW
from ..transform import shape

KINDS = ("point", "area")
MAX_ITEMS, MAX_KEYS = 12, 4000
SIDE, RATE, CHUNK = 640, 30., 8.   # tracked size, frames a second, seconds decoded at once when going back
SEEN, FOUND_AGAIN, CLEAR = .6, .78, .9   # correlation that counts as seen, as found after a loss, and as fully seen
BRIDGED = .4                       # a gap this short between two known places is covered
TOLERANCE = .0004                  # shares of the picture a stored path may differ from the measured one


# ---------- stored form ----------
def _num(name, value, lo, hi):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not lo <= value <= hi:
        raise ValueError("%s is a number from %s to %s" % (name, lo, hi))
    return round(float(value), 5)


def checked(value):
    if set(value) - {"items", "follow", "zoom"}:
        raise ValueError("tracked takes items, follow and zoom.")
    out, items = {}, value.get("items") or []
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise ValueError("A clip holds up to %d tracked targets." % MAX_ITEMS)
    kept, seen = [], set()
    for row in items:
        if not isinstance(row, dict) or not row.get("id") or row.get("id") in seen or row.get("kind", "area") not in KINDS:
            raise ValueError("A tracked target needs its own id and a kind: point or area.")
        seen.add(row["id"])
        keys = row.get("keys") or []
        if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_KEYS or any(not isinstance(k, (list, tuple)) or len(k) != 5 for k in keys):
            raise ValueError("A tracked target has 1 to %d places [t, x, y, w, h]." % MAX_KEYS)
        keys = sorted([_num("t", k[0], 0, 1e7), *(_num("Place", v, -5, 6) for v in k[1:3]), *(_num("Size", v, .0001, 10) for v in k[3:])] for k in keys)
        spans = [[_num("t", a, 0, 1e7), _num("t", b, 0, 1e7)] for a, b in row.get("lost") or []]
        item = dict(id=str(row["id"])[:40], name=str(row.get("name") or "Target")[:60], kind=row.get("kind", "area"), keys=keys)
        if spans:
            item["lost"] = sorted(s for s in spans if s[1] > s[0])
        if row.get("fixes"):
            item["fixes"] = sorted({_num("t", t, 0, 1e7) for t in row["fixes"]})
        kept.append(item)
    if kept:
        out["items"] = kept
    f = value.get("follow")
    if f:
        if not isinstance(f, dict) or not f.get("clip") or not f.get("item") or f.get("lost", "hide") not in ("hide", "hold") or len(f.get("at") or ()) != 2:
            raise ValueError("follow takes clip, item, at [x, y] and lost: hide or hold.")
        out["follow"] = dict(clip=str(f["clip"])[:80], item=str(f["item"])[:40], at=[_num("at", v, -10, 11) for v in f["at"]])
        if f.get("lost") == "hold":
            out["follow"]["lost"] = "hold"
    z = value.get("zoom")
    if z:
        if not isinstance(z, dict) or not z.get("item"):
            raise ValueError("zoom takes item and amount.")
        out["zoom"] = dict(item=str(z["item"])[:40], amount=_num("Zoom amount", z.get("amount", 1.5), 1, 5))
    return out


# ---------- reading a path ----------
def item(clip, ident):
    return next((i for i in ((clip or {}).get("tracked") or {}).get("items") or [] if i["id"] == ident), None)


def position(target, t):
    """Where the target is at source second t; before and after its path it stays at the end of it."""
    keys = target["keys"]
    n = bisect.bisect_right([k[0] for k in keys], t)
    if n == 0 or n == len(keys):
        k = keys[max(0, n - 1)]
        return dict(x=k[1], y=k[2], w=k[3], h=k[4])
    a, b = keys[n - 1], keys[n]
    k = (t - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 1.
    return {name: a[i] + (b[i] - a[i]) * k for i, name in enumerate(("x", "y", "w", "h"), 1)}


def lost_at(target, t):
    return any(a <= t <= b for a, b in target.get("lost") or [])


def gaps(target, lo, hi):
    """Stretches of lo..hi where nobody knows where the target is: lost, or outside its path."""
    first, last = target["keys"][0][0], target["keys"][-1][0]
    rows = [list(s) for s in target.get("lost") or []]
    if first > lo + .1:
        rows.append([lo, first])
    if last < hi - .1:
        rows.append([last, hi])
    rows = sorted([max(lo, a), min(hi, b)] for a, b in rows if b > lo and a < hi)
    out = []
    for a, b in rows:
        if out and a <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def used(clip, start=0., span=None):
    """Lowest and highest source second the clip shows from its second ``start`` for ``span`` seconds."""
    length = hooks.clip_length(clip)
    end = min(length, start + span) if span is not None else length
    seen = [hooks.source_at(clip, start + (end - start) * n / 60) for n in range(61)]
    return min(seen), max(seen)


def clock(t):
    return "%d:%04.1f" % (int(t // 60), t % 60)


def problems(clip, rows=None, start=0., span=None):
    """Privacy blurs of a clip that do not know where their target is, in words for a person."""
    out = []
    for m in rows if rows is not None else clip.get("masks") or []:
        if not m.get("privacy") or not m.get("on", True) or not m.get("follow"):
            continue
        name, target = m.get("name") or "Blur", item(clip, m["follow"]["item"])
        if target is None:
            out.append(dict(mask=m["id"], start=0., end=0., text="The privacy blur “%s” has no target any more. Track it again or turn Follow off." % name))
            continue
        lo, hi = used(clip, start, span)
        for a, b in gaps(target, lo, hi):
            out.append(dict(mask=m["id"], item=target["id"], start=a, end=b,
                            text="The privacy blur “%s” loses its target from %s to %s of the source. Open Track, correct its place there, then export again." % (name, clock(a), clock(b))))
    return out


def guard(clip, rows, ctx):
    """Stops an export instead of letting a privacy blur miss."""
    span = 0. if ctx.held else max(0., min(ctx.length - ctx.local, float(ctx.extent)))
    found = problems(clip, rows, ctx.local, span)
    if found:
        from ..render.graph import UnsupportedComposition
        raise UnsupportedComposition(found[0]["text"])


# ---------- from the picture to the finished frame ----------
def effect_zoom(effect, p):
    if effect == "crash":
        return 1 + .3 * (1 - (1 - min(1, p / .25)) ** 3)
    if effect == "slow":
        return 1 + .035 * p
    return 1.


def unzoomed(clip, media, p, u, v, W, H):
    """A place in the picture (shares) as a place in the frame (pixels), as the clip stands at its second p."""
    from . import cleanup
    u, v = cleanup.steady_point(clip, media, hooks.source_at(clip, p), u, v)
    sw, sh = float(media.get("w") or W), float(media.get("h") or H)
    rows = clip.get("anim") or []
    at = {k: motion.value(rows, k, p) for k in ("x", "y", "scale", "rot")} if rows else motion.IDENTITY
    fit = (max if clip.get("fit") == "cover" else min)(W / sw, H / sh)
    scale = fit * float(clip.get("scale") or 1) * at["scale"] * effect_zoom(clip.get("effect"), p)
    # Pulled corners, stretch, skew and anchor as they are drawn. A crop only hides edges: nothing moves.
    x, y = shape.at(shape.matrix(clip, sw * scale, sh * scale), u, v)
    x = -x if clip.get("flip") else x
    turn = (float(clip.get("rot") or 0) + at["rot"]) * math.pi / 180
    return (W / 2 + (float(clip.get("x") or 0) + at["x"]) * W / 100 + x * math.cos(turn) - y * math.sin(turn),
            H / 2 + (float(clip.get("y") or 0) + at["y"]) * H / 100 + x * math.sin(turn) + y * math.cos(turn))


def focus(clip, media, p, W, H):
    """(left, top, amount) of the part of the frame a zoom shows, or None. Half a second is averaged: no jitter."""
    z = (clip.get("tracked") or {}).get("zoom")
    target = item(clip, z["item"]) if z else None
    if not target or z["amount"] <= 1:
        return None
    length, sx, sy = hooks.clip_length(clip), 0., 0.
    for n in range(-5, 6):
        q = min(length, max(0., p + n * .05))
        now = position(target, hooks.source_at(clip, q))
        x, y = unzoomed(clip, media, q, now["x"], now["y"], W, H)
        sx, sy = sx + x / 11, sy + y / 11
    w, h = W / z["amount"], H / z["amount"]
    return min(W - w, max(0., sx - w / 2)), min(H - h, max(0., sy - h / 2)), z["amount"]


def to_frame(clip, media, p, u, v, W, H):
    x, y = unzoomed(clip, media, p, u, v, W, H)
    part = focus(clip, media, p, W, H)
    return ((x - part[0]) * part[2], (y - part[1]) * part[2]) if part else (x, y)


def shift(clip, host, media, p, W, H):
    """(dx, dy, shown) of a clip that sticks to an item of ``host``, at the clip's second p."""
    f = clip["tracked"]["follow"]
    target = item(host, f["item"])
    if target is None:
        return 0., 0., True
    q = min(hooks.clip_length(host), max(0., float(clip["start"]) + p - float(host["start"])))
    t = hooks.source_at(host, q)
    now = position(target, t)
    x, y = to_frame(host, media, q, now["x"], now["y"], W, H)
    return x - f["at"][0] * W, y - f["at"][1] * H, f.get("lost") == "hold" or not lost_at(target, t)


# ---------- export ----------
def thin(rows, tolerance):
    """Fewer points of [(t, value...)] that stay within ``tolerance`` of every one left out."""
    if len(rows) < 3:
        return list(rows)
    keep, todo = {0, len(rows) - 1}, [(0, len(rows) - 1)]
    while todo:
        a, b = todo.pop()
        (ta, *va), (tb, *vb), worst, at = rows[a], rows[b], tolerance, None
        for n in range(a + 1, b):
            k = (rows[n][0] - ta) / (tb - ta) if tb > ta else 0.
            off = max(abs(v - (p + (q - p) * k)) for v, p, q in zip(rows[n][1:], va, vb))
            if off > worst:
                worst, at = off, n
        if at is not None:
            keep.add(at)
            todo += [(a, at), (at, b)]
    return [rows[n] for n in sorted(keep)]


def curve(rows, var):
    """FFmpeg expression through [(t, value)]: a balanced tree of tests, so long paths stay quick."""
    def text(v):
        return format(float(v), ".7g")

    def part(a, b):
        if b - a == 1:
            (t0, v0), (t1, v1) = rows[a], rows[b]
            if t1 <= t0 or v0 == v1:
                return text(v0)
            return "(%s+(%s)*(%s-(%s)))" % (text(v0), text((v1 - v0) / (t1 - t0)), var, text(t0))
        middle = (a + b) // 2
        return "if(lt(%s,%s),%s,%s)" % (var, text(rows[middle][0]), part(a, middle), part(middle, b))
    if len(rows) == 1:
        return text(rows[0][1])
    first, last = rows[0], rows[-1]
    return "if(lt({0},{1}),{2},if(gte({0},{3}),{4},{5}))".format(var, text(first[0]), text(first[1]), text(last[0]), text(last[1]), part(0, len(rows) - 1))


def _times(ctx):
    """(output second, clip second) of every frame the clip is on screen, for the stage "placed"."""
    if ctx.held:
        return [(0., ctx.local)]
    begin, fps = float(ctx.clip_start) - float(ctx.origin), float(ctx.fps)
    first = max(0, math.floor(begin * fps))
    last = math.ceil(min(float(ctx.extent), begin + ctx.length) * fps) + 1
    return [(n / fps, min(ctx.length, max(0., n / fps - begin))) for n in range(first, last + 1)]


def _media(ctx, clip):
    return next((m for m in ctx.request["media"] if m["id"] == clip.get("mediaId")), {})


def stick(clip, ctx):
    """Export stage "placed": the clip moves with what it sticks to."""
    f = (clip.get("tracked") or {}).get("follow")
    host = next((c for c in ctx.request["sequence"]["clips"] if f and c["id"] == f["clip"]), None)
    if not host or not item(host, f["item"]):
        return []
    ctx.clip_start = clip["start"]
    media, rows, hidden = _media(ctx, host), [], []
    for t, p in _times(ctx):
        dx, dy, shown = shift(clip, host, media, p, ctx.w, ctx.h)
        rows.append((t, dx, dy))
        if not shown:
            if hidden and hidden[-1][1] >= t - 1.5 / float(ctx.fps):
                hidden[-1][1] = t
            else:
                hidden.append([t, t])
    x, y = (curve(thin([(r[0], r[n]) for r in rows], .2), "t") for n in (1, 2))
    half = .5 / float(ctx.fps)
    enable = ":enable='not(%s)'" % "+".join("between(t,%.4f,%.4f)" % (a - half, b + half) for a, b in hidden) if hidden and not ctx.held else ""
    if ctx.held and hidden:
        enable = ":enable=0"

    def wire(graph, src, dst):
        empty, picture, blank = ctx.label(), ctx.label(), ctx.label()
        graph.append("[%s]format=rgba,split[%s][%s]" % (src, empty, picture))
        graph.append("[%s]lutrgb=r=0:g=0:b=0:a=0[%s]" % (empty, blank))
        graph.append("[%s][%s]overlay=x='round(%s)':y='round(%s)':format=auto%s[%s]" % (blank, picture, x, y, enable, dst))
    return [wire]


def zoomed(clip, ctx):
    """Export stage "placed": enlarged around the target."""
    media = _media(ctx, clip) or ctx.media
    # A turned clip comes here without its x and y: they are already in the picture. The path needs them.
    whole = next((c for c in ctx.request["sequence"]["clips"] if c["id"] == clip["id"]), clip)
    clip = {**clip, "x": whole.get("x"), "y": whole.get("y")}
    ctx.clip_start = clip["start"]
    rows = [(t, focus(clip, media, p, ctx.w, ctx.h)) for t, p in _times(ctx)]
    if not rows[0][1]:
        return []
    k = rows[0][1][2]
    x, y = (curve(thin([(t, part[n] * k) for t, part in rows], .2), "t") for n in (0, 1))
    return ["scale=w=%d:h=%d:flags=bilinear" % (round(ctx.w * k), round(ctx.h * k)),
            "crop=w=%d:h=%d:x='%s':y='%s':exact=1" % (ctx.w, ctx.h, x, y)]


# ---------- the tracker ----------
def frames(ffmpeg, path, start, span, width, height, rate, pad=0, check=None):
    """Grey frames of a file as bytes: (source second, picture), padded by ``pad`` grey pixels on every side.
    Slightly soft: a patch then still matches a pixel beside its place, so a coarse search finds the way."""
    size = (width + 2 * pad) * (height + 2 * pad)
    # From a little earlier: the first picture is the one on screen at ``start``, not the next one.
    lead = min(.5, max(0., start))
    chain = "fps=%s:round=up:start_time=%.6f,scale=%d:%d:flags=area,format=gray,gblur=sigma=1.2" % (format(rate, ".6f"), lead, width, height)
    if pad:
        chain += ",pad=%d:%d:%d:%d:color=gray" % (width + 2 * pad, height + 2 * pad, pad, pad)
    argv = [str(ffmpeg), "-nostdin", "-hide_banner", "-v", "error", "-ss", "%.6f" % (max(0., start) - lead), "-t", "%.6f" % (span + lead),
            "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:v:0", "-an", "-vf", chain, "-f", "rawvideo", "pipe:1"]
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    n = 0
    try:
        while True:
            if check:
                check()
            raw = proc.stdout.read(size)
            if len(raw) < size:
                break
            yield start + n / rate, raw
            n += 1
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        proc.wait()


class Patch:
    """A grid of samples around a place, compared by normalised correlation."""
    def __init__(self, stride, half_w, half_h, cells=22, scale=1.):
        self.stride = stride
        nx, ny = (max(6, min(cells, int(2 * half) + 1)) for half in (half_w, half_h))
        xs = [round((i / (nx - 1) - .5) * 2 * half_w * scale) for i in range(nx)]
        ys = [round((i / (ny - 1) - .5) * 2 * half_h * scale) for i in range(ny)]
        self.left, self.top = -min(xs), -min(ys)
        self.pick = operator.itemgetter(*[(y + self.top) * stride + x + self.left for y in ys for x in xs])

    def take(self, raw, x, y):
        base = (y - self.top) * self.stride + x - self.left
        return self.pick(memoryview(raw)[base:])

    @staticmethod
    def flat(values):
        mean = sum(values) / len(values)
        rest = [v - mean for v in values]
        return rest, math.sqrt(sum(map(operator.mul, rest, rest)))

    def match(self, raw, x, y, known):
        got = self.take(raw, x, y)
        rest, power = known
        n, total = len(got), sum(got)
        spread = sum(map(operator.mul, got, got)) - total * total / n
        if spread <= n * .5 or power <= 1e-6:
            return 0.
        return sum(map(operator.mul, rest, got)) / (power * math.sqrt(spread))


def peak(a, b, c):
    """Where between -.5 and .5 the top of three neighbouring scores lies."""
    bend = a - 2 * b + c
    return max(-.5, min(.5, .5 * (a - c) / bend)) if bend < -1e-9 else 0.


class Tracker:
    def __init__(self, raw, width, height, pad, x, y, w, h, area=True):
        self.width, self.height, self.pad, self.stride = width, height, pad, width + 2 * pad
        self.area, self.w, self.h, self.scale = area, w, h, 1.
        # A thin rim of the surroundings: a target without texture is known by its edge.
        self.half = tuple(max(5., min(pad - 6., side / 2 * 1.04 + 1)) for side in (w, h))
        self.rough = Patch(self.stride, *self.half, cells=11)
        self.fine = {1.: Patch(self.stride, *self.half)}
        self.x, self.y, self.vx, self.vy, self.away = x, y, 0., 0., 0
        cx, cy = self.cell(x, y)
        self.offset = x + pad - cx, y + pad - cy
        self.first = {p: p.flat(p.take(raw, cx, cy)) for p in (self.rough, self.fine[1.])}
        self.recent, self.age = dict(self.first), 0

    def cell(self, x, y):
        return round(x + self.pad), round(y + self.pad)

    def at_scale(self, scale):
        scale = round(scale, 3)
        if scale not in self.fine:
            self.fine[scale] = Patch(self.stride, *self.half, scale=scale)
        return self.fine[scale]

    def inside(self, cx, cy, patch):
        return patch.left <= cx < self.stride - patch.left - 1 and patch.top <= cy < self.height + 2 * self.pad - patch.top - 1

    def step(self, raw):
        """The next frame: (x, y, w, h, confidence, seen)."""
        fine, known = self.at_scale(self.scale), self.fine[1.]
        px, py = self.x + self.vx, self.y + self.vy
        reach = max(14., min(self.half) * .9) + 1.5 * math.hypot(self.vx, self.vy)
        if self.away:
            reach = min(max(self.width, self.height) * .6, reach * (1 + self.away / 4))
        stride = max(2, int(min(self.half) / 5), math.ceil(reach / 14))
        cx, cy = self.cell(px - self.offset[0], py - self.offset[1])
        found, count = [], int(reach // stride)
        rough = self.rough
        for j in range(-count, count + 1):
            for i in range(-count, count + 1):
                x, y = cx + i * stride, cy + j * stride
                if self.inside(x, y, rough) and self.inside(x, y, fine):
                    found.append((rough.match(raw, x, y, self.recent[rough]), x, y))
        found.sort(reverse=True)
        best = (-1., cx, cy)
        cache = {}

        def score(x, y):
            if (x, y) not in cache:
                cache[x, y] = max(fine.match(raw, x, y, self.first[known]), .99 * fine.match(raw, x, y, self.recent[known])) if self.inside(x, y, fine) else -1.
            return cache[x, y]
        for _, x, y in found[:6]:
            top, hop = score(x, y), max(1, stride // 2)
            while hop:
                near = max((score(x + i * hop, y + j * hop), x + i * hop, y + j * hop) for i in (-1, 0, 1) for j in (-1, 0, 1))
                if near[0] > top:
                    top, x, y = near
                else:
                    hop //= 2
            if top > best[0]:
                best = (top, x, y)
        sure, x, y = best
        # Found again: the further from where it should be, the better it has to match.
        far = math.hypot(x - cx, y - cy) / max(self.width, self.height)
        seen = sure >= (FOUND_AGAIN + .15 * min(1., far * 4) if self.away else SEEN)
        if seen:
            nx = x - self.pad + self.offset[0] + peak(score(x - 1, y), sure, score(x + 1, y))
            ny = y - self.pad + self.offset[1] + peak(score(x, y - 1), sure, score(x, y + 1))
            if not (0 <= nx <= self.width and 0 <= ny <= self.height):
                seen = False
        if not seen:
            self.away += 1
            self.vx, self.vy = self.vx * .9, self.vy * .9
            self.x, self.y = min(self.width, max(0., px)), min(self.height, max(0., py))
            return self.x, self.y, self.w * self.scale, self.h * self.scale, max(0., sure), False
        if self.area:
            sizes = [(self.at_scale(k).match(raw, x, y, self.first[known]) if self.inside(x, y, self.at_scale(k)) else -1., k)
                     for k in (self.scale * .97, self.scale * 1.03) if .25 <= k <= 4]
            now = fine.match(raw, x, y, self.first[known])
            other = max(sizes) if sizes else (-1., 1.)
            if other[0] > now + .008:
                self.scale = round(other[1], 3)
        if self.away:
            self.vx = self.vy = 0.
        else:
            self.vx, self.vy = .5 * self.vx + .5 * (nx - self.x), .5 * self.vy + .5 * (ny - self.y)
        self.x, self.y, self.away, self.age = nx, ny, 0, self.age + 1
        # What the target looks like now helps the next frames, but never far from what was picked.
        if self.age % 5 == 0 and sure > .8 and abs(self.scale - 1) < .02 and fine.match(raw, x, y, self.first[known]) > .55:
            self.recent = {p: p.flat(p.take(raw, x, y)) for p in (self.rough, known)}
        return nx, ny, self.w * self.scale, self.h * self.scale, sure, True


def size_for(media, side=SIDE):
    w, h = float(media.get("w") or 1280), float(media.get("h") or 720)
    k = min(1., side / max(w, h))
    return max(16, round(w * k / 2) * 2), max(16, round(h * k / 2) * 2)


def rate_of(media):
    try:
        rate = float(Fraction(str(media.get("fps") or RATE)))
    except (ValueError, ZeroDivisionError):
        rate = RATE
    return rate if 1 <= rate <= 1000 else RATE


def on_frame(media, t):
    """The time of the source frame that is on screen at source second t."""
    rate = rate_of(media)
    return max(0., math.floor(t * rate + .01) / rate)


def follow_target(ffmpeg, path, media, box, at, lo, hi, kind="area", check=None, progress=None):
    """Track ``box`` {x, y, w, h}, picked at source second ``at``, over lo..hi.
    Returns {keys, lost, confidence: [[t, 0..1]]}."""
    width, height = size_for(media)
    rate, at = min(RATE, rate_of(media)), on_frame(media, at)
    w, h = box["w"] * width, box["h"] * height
    pad = int(max(w, h) * .7) + 12
    pad = min(pad + pad % 2, max(width, height))
    step, total = 1 / rate, max(step_or(hi - lo, rate), 1)
    rows, done = {}, 0

    def note(t, got):
        rows[round(t, 5)] = (got[0] / width, got[1] / height, max(.0001, got[2] / width), max(.0001, got[3] / height), got[4], got[5])

    def tell():
        if progress and done % 10 == 0:
            progress(min(1., done / total))
    start = [None]

    def begin(raw):
        start[0] = raw
        return Tracker(raw, width, height, pad, box["x"] * width, box["y"] * height, w, h, kind == "area")
    tracker = None
    for t, raw in frames(ffmpeg, path, at, max(step, hi - at + step), width, height, rate, pad, check):
        if t > hi + step:
            break
        if tracker is None:
            tracker = begin(raw)
            note(t, (box["x"] * width, box["y"] * height, w, h, 1., True))
        else:
            note(t, tracker.step(raw))
        done += 1
        tell()
    if tracker is None:
        raise ValueError("There is no picture at that time of the video.")
    if at > lo + step / 2:
        tracker, end = begin(start[0]), at
        while end > lo + step / 2:
            count = min(round(CHUNK * rate), math.ceil((end - lo) * rate - 1e-6))
            base = max(0., end - count * step)
            for t, raw in reversed([f for f in frames(ffmpeg, path, base, count * step, width, height, rate, pad, check)][:count]):
                if check:
                    check()
                note(t, tracker.step(raw))
                done += 1
                tell()
            end = base
            if base <= 0:
                break
    return packed(rows, step)


def step_or(span, rate):
    return int(span * rate) + 1


def packed(rows, step):
    """Measured places as a stored path: straight between known places, and the stretches that were lost."""
    times, keys, lost = sorted(rows), [], []
    # Half hidden is not known either: beside a loss, unsure places pull towards what covers the target.
    known = {t: rows[t][5] for t in times}
    for order in (times, times[::-1]):
        near = 0
        for t in order:
            if not rows[t][5]:
                near = round(.4 / step)
            elif near and rows[t][4] < CLEAR:
                known[t], near = False, near - 1
            else:
                near = 0
    for t in times:
        if known[t]:
            keys.append((t, *rows[t][:4]))
        elif lost and t - lost[-1][1] <= step * 1.5:
            lost[-1][1] = t
        else:
            lost.append([t, t])
    if not keys:
        raise ValueError("The target was not found again. Pick a place with more contrast.")
    lost = [[max(0., round(a - step / 2, 5)), round(b + step / 2, 5)] for a, b in lost if b - a >= step * .5 or b == times[-1] or a == times[0]]
    # A long still path would drift between far keys when it is edited: keep one a second at least.
    slim, last = [], None
    wanted = {k[0] for k in thin(keys, TOLERANCE)}
    for k in keys:
        if k[0] in wanted or last is None or k[0] - last >= 1:
            slim.append([round(v, 5) for v in k])
            last = k[0]
    sure = [[t, round(rows[t][4], 2)] for t in times[::max(1, len(times) // 400)]]
    return dict(keys=slim, lost=lost, confidence=sure)


def merge(target, made, lo, hi):
    """``target`` with its path between lo and hi replaced; places set by hand are kept."""
    fixes = [t for t in target.get("fixes") or []]
    by_hand = [k for k in target["keys"] if any(abs(k[0] - t) < 1e-4 for t in fixes)]
    keys = {k[0]: k for k in target["keys"] if k[0] < lo - 1e-6 or k[0] > hi + 1e-6}
    keys.update({k[0]: k for k in made["keys"] if all(abs(k[0] - f[0]) > .02 for f in by_hand)})
    keys.update({k[0]: k for k in by_hand})
    lost = [s for s in target.get("lost") or [] if s[1] <= lo or s[0] >= hi]
    lost += [[s[0], min(s[1], lo)] for s in target.get("lost") or [] if s[0] < lo < s[1]] + [[max(s[0], hi), s[1]] for s in target.get("lost") or [] if s[0] < hi < s[1]]
    out = dict(target, keys=[keys[t] for t in sorted(keys)], lost=sorted(lost + made["lost"]))
    return out if out["lost"] else {k: v for k, v in out.items() if k != "lost"}


def corrected(target, t, x, y):
    """A place set by hand at source second t. Inside a lost stretch it anchors the path there."""
    size, t = position(target, t), round(float(t), 5)
    hole = next((s for s in target.get("lost") or [] if s[0] <= t <= s[1]), None)
    fixes = sorted(set(target.get("fixes") or []) | {t})
    hand = {k[0] for k in target["keys"] if any(abs(k[0] - f) < 1e-4 for f in fixes)}
    near = (hole[0], hole[1]) if hole else (t - .15, t + .15)
    keys = [k for k in target["keys"] if k[0] in hand - {t} or not near[0] <= k[0] <= near[1]]
    keys = sorted(keys + [[t, round(float(x), 5), round(float(y), 5), size["w"], size["h"]]])
    lost = []
    for a, b in target.get("lost") or []:
        parts = [[a, t], [t, b]] if hole and [a, b] == list(hole) else [[a, b]]
        lost += [p for p in parts if p[1] - p[0] > (BRIDGED if len(parts) == 2 else 0)]
    out = dict(target, keys=keys, fixes=fixes, lost=lost)
    return out if lost else {k: v for k, v in out.items() if k != "lost"}
