"""Framing a clip for another format so that what matters stays in the picture.

What matters is a clip's ``keep``: [{name, hard, keys: [{t, box}], from, to}], box = [left, top, width, height] as
shares of the source picture, t in source seconds; between keys the box moves in a straight line. A hard box must
be visible in every frame. Four ways to frame, tried in this order of preference:

crop    fills the frame and moves with the boxes: position keys (x or y), the calmest path that keeps them inside
split   two parts of the picture under each other, for things too far apart for one crop
inset   the main thing fills the frame, a small one is shown on top of it
full    the whole picture over a soft copy of itself

split, inset and full are a clip's ``layout``: {kind, panes: [{src, dst}], ground}, boxes as shares again. The
export draws it from here, the preview from ui/versions.js. Every clip and every shot inside it is framed on its own.
"""
from __future__ import annotations

from copy import deepcopy
import math

from ..edit import anim as motion
from ..render import hooks
from ..transform import shape

LAYOUTS = ("crop", "split", "inset", "full")
MARGIN = .012        # of the source, between a box and the edge
CALM = .1            # what moves may wander this far from the middle before the crop follows
FAST = .45           # source widths a second: faster than this is hard to watch
FRAME = 1 / 30


# ---- what to keep ----

def checked_box(box):
    if not isinstance(box, (list, tuple)) or len(box) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in box):
        raise ValueError("A box is [left, top, width, height] as shares of the picture, 0 to 1")
    x, y, w, h = map(float, box)
    if x < -1e-6 or y < -1e-6 or w <= 0 or h <= 0 or x + w > 1 + 1e-6 or y + h > 1 + 1e-6:
        raise ValueError("A box lies inside the picture: left + width and top + height are at most 1")
    return [round(v, 5) for v in (max(0., x), max(0., y), w, h)]


def checked_keep(rows):
    out = []
    if len(rows) > 40:
        raise ValueError("At most 40 boxes on a clip")
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"name", "hard", "keys", "from", "to"} or not isinstance(row.get("keys"), list) or not 0 < len(row["keys"]) <= 5000:
            raise ValueError("Each box to keep is {name, hard, keys: [{t, box}], from, to}")
        keys = []
        for key in row["keys"]:
            t = key.get("t") if isinstance(key, dict) else None
            if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t) or t < 0:
                raise ValueError("t is the second in the source video")
            keys.append(dict(t=round(float(t), 4), box=checked_box(key.get("box"))))
        clean = dict(name=str(row.get("name") or "Box")[:60], hard=row.get("hard") is not False, keys=sorted(keys, key=lambda k: k["t"]))
        for edge in ("from", "to"):
            if row.get(edge) is not None:
                clean[edge] = float(row[edge])
        out.append(clean)
    return out


def checked_layout(layout):
    if layout.get("kind") not in LAYOUTS[1:] or not isinstance(layout.get("panes"), list) or not 1 <= len(layout["panes"]) <= 6 or set(layout) - {"kind", "panes", "ground"}:
        raise ValueError("layout is {kind: split, inset or full, panes: [{src, dst}], ground}")
    panes = []
    for pane in layout["panes"]:
        if not isinstance(pane, dict) or set(pane) != {"src", "dst"}:
            raise ValueError("A pane is {src, dst}")
        panes.append(dict(src=checked_box(pane["src"]), dst=checked_box(pane["dst"])))
    return dict(kind=layout["kind"], panes=panes, ground=bool(layout.get("ground", True)))


def box_at(row, t):
    """The box at a source second, or None when it does not count there."""
    if t < row.get("from", -1e9) - 1e-6 or t > row.get("to", 1e9) + 1e-6:
        return None
    keys = row["keys"]
    if t <= keys[0]["t"]:
        return keys[0]["box"]
    for a, b in zip(keys, keys[1:]):
        if t < b["t"]:
            k = (t - a["t"]) / (b["t"] - a["t"])
            return [p + (q - p) * k for p, q in zip(a["box"], b["box"])]
    return keys[-1]["box"]


def path(row, sources):
    """All the places of a box over these source seconds, as one box, or None."""
    seen = [b for b in (box_at(row, t) for t in sources) if b]
    if not seen:
        return None
    x, y = min(b[0] for b in seen), min(b[1] for b in seen)
    return [x, y, max(b[0] + b[2] for b in seen) - x, max(b[1] + b[3] for b in seen) - y]


# ---- the calmest way through ----

def taut(ts, lo, hi):
    """The shortest way through a corridor: straight where it can be, turning only at its corners."""
    n = len(ts)
    a, b, ia, ib, start = lo[0], hi[0], 0, 0, None
    for i in range(n):
        if lo[i] > b:
            start = (ib, b)
            break
        if hi[i] < a:
            start = (ia, a)
            break
        if lo[i] > a:
            a, ia = lo[i], i
        if hi[i] < b:
            b, ib = hi[i], i
    if start is None:
        return None, (a, b)
    points = [(0, start[1])] + ([start] if start[0] else [])
    i, y = start
    while i < n - 1:
        low, high, il, ih, turn = -math.inf, math.inf, i, i, None
        for j in range(i + 1, n):
            dt = ts[j] - ts[i]
            s_lo, s_hi = (lo[j] - y) / dt, (hi[j] - y) / dt
            if s_lo > high:
                turn = (ih, hi[ih])
                break
            if s_hi < low:
                turn = (il, lo[il])
                break
            if s_lo >= low:
                low, il = s_lo, j
            if s_hi <= high:
                high, ih = s_hi, j
        if turn is None:
            slope = min(max(0., low), high)
            points.append((n - 1, y + slope * (ts[-1] - ts[i])))
            break
        points.append(turn)
        i, y = turn
    out, k = [], 0
    for i in range(n):
        while k < len(points) - 2 and i > points[k + 1][0]:
            k += 1
        (i0, y0), (i1, y1) = points[k], points[min(k + 1, len(points) - 1)]
        out.append(y0 if i1 == i0 else y0 + (y1 - y0) * (ts[i] - ts[i0]) / (ts[i1] - ts[i0]))
    return out, None


def soften(ts, ys, lo, hi, span=.35):
    """Round the corners off, still inside the corridor."""
    if len(ts) < 3:
        return ys
    r, total, sums = max(1, int(span / max(1e-6, ts[1] - ts[0]))), 0., [0.]
    for y in ys:
        total += y
        sums.append(total)
    out = []
    for i in range(len(ys)):
        k = min(r, i, len(ys) - 1 - i)
        out.append(min(max((sums[i + k + 1] - sums[i - k]) / (2 * k + 1), lo[i]), hi[i]))
    return out


def thin(ts, ys, tolerance=.0012, most=400):
    """The fewest points that draw the same line."""
    while True:
        keep, stack = {0, len(ts) - 1}, [(0, len(ts) - 1)]
        while stack:
            a, b = stack.pop()
            worst, at = tolerance, None
            for i in range(a + 1, b):
                k = (ts[i] - ts[a]) / (ts[b] - ts[a])
                off = abs(ys[i] - ys[a] - (ys[b] - ys[a]) * k)
                if off > worst:
                    worst, at = off, i
            if at is not None:
                keep.add(at)
                stack += [(a, at), (at, b)]
        if len(keep) <= most:
            return sorted(keep)
        tolerance *= 2


# ---- one clip ----

class Shot:
    """A clip in a frame: how much of the source a crop shows and where it can stand."""

    def __init__(self, clip, media, frame):
        self.clip, (self.W, self.H) = clip, frame
        self.w, self.h = float(media.get("w") or 1920), float(media.get("h") or 1080)
        self.length = hooks.clip_length(clip)
        cover = max(self.W / self.w, self.H / self.h)
        # The part of the source seen across and down when the picture fills the frame.
        self.seen = (min(1., self.W / (self.w * cover)), min(1., self.H / (self.h * cover)))
        self.axis = 0 if self.seen[0] <= self.seen[1] else 1
        n = max(2, min(9000, int(math.ceil(self.length / FRAME)) + 1))
        self.ts = [self.length * i / (n - 1) for i in range(n)]
        self.at = [hooks.source_at(clip, t) for t in self.ts]
        self.cuts = [s["start"] for s in media.get("scenes") or [] if isinstance(s, dict) and isinstance(s.get("start"), (int, float))]
        self.keep = [r for r in clip.get("keep") or []]

    def parts(self):
        """Index ranges of the shots inside the clip: each is framed on its own."""
        edges = [i for i in range(1, len(self.at)) if any(min(self.at[i - 1], self.at[i]) < c <= max(self.at[i - 1], self.at[i]) for c in self.cuts)]
        edges = [i for i, before in zip(edges, [0] + edges) if i - before > 3 and len(self.at) - i > 3]
        return list(zip([0] + edges, edges + [len(self.at)]))

    def place(self, middle):
        """Percent of the frame the picture moves so that ``middle`` of the source is in the middle."""
        return (.5 - middle) / self.seen[self.axis] * 100

    def middle(self, clip, t):
        """The other way round, for a finished clip."""
        key = "xy"[self.axis]
        return .5 - (float(clip.get(key) or 0) + motion.value(clip.get("anim") or [], key, t)) / 100 * self.seen[self.axis]


def crop(shot, aim=None):
    """Position keys that keep every hard box in, or why it can't be done. aim: middle of what moves, per sample."""
    k, half = shot.axis, shot.seen[shot.axis] / 2
    hard, soft = [r for r in shot.keep if r["hard"]], [r for r in shot.keep if not r["hard"]]
    middles, lost, fastest = [], {}, 0.
    for first, last in shot.parts():
        lo, hi = [], []
        for i in range(first, last):
            a, b = half, 1 - half
            boxes = [(r, box_at(r, shot.at[i])) for r in hard]
            for row, box in boxes:
                if box and box[1 - k] + box[3 - k] > 1 + 1e-6:
                    lost.setdefault(row["name"], shot.ts[i])
            boxes = [(r, b_) for r, b_ in boxes if b_]
            left, right = min([b_[k] for _, b_ in boxes] or [1.]), max([b_[k] + b_[k + 2] for _, b_ in boxes] or [0.])
            if boxes:
                gap = max(0., min(MARGIN, (2 * half - (right - left)) / 2))
                a, b = max(a, right + gap - half), min(b, left - gap + half)
            if a > b + 1e-9:
                middle = (left + right) / 2
                for row, b_ in boxes:
                    if b_[k] < middle - half or b_[k] + b_[k + 2] > middle + half:
                        lost.setdefault(row["name"], shot.ts[i])
                a = b = min(max(middle, half), 1 - half)
            a, b = min(a, b), max(a, b)
            # What is only nice to have pulls inside what is needed.
            wish = [b_[k] + b_[k + 2] / 2 for b_ in (box_at(r, shot.at[i]) for r in soft) if b_]
            wish = sum(wish) / len(wish) if wish else aim[i] if aim and not boxes else None
            if wish is not None:
                a, b = min(max(wish - CALM * half * 2, a), b), max(min(wish + CALM * half * 2, b), a)
            lo.append(a)
            hi.append(b)
        ts = shot.ts[first:last]
        line, free = taut(ts, lo, hi)
        if line is None:
            rest = .5
            if hard or soft or aim:
                rest = (free[0] + free[1]) / 2
            line = [min(max(rest, free[0]), free[1])] * len(ts)
        else:
            line = soften(ts, line, lo, hi)
            fastest = max([fastest] + [abs(q - p) / (b - a) for p, q, a, b in zip(line, line[1:], ts, ts[1:])])
        middles.append(line)
    keys, still = [], all(max(m) - min(m) < 1e-6 for m in middles) and len(middles) == 1
    base = shot.place(middles[0][0]) if still else shot.place((min(min(m) for m in middles) + max(max(m) for m in middles)) / 2)
    if not still:
        for n, ((first, last), line) in enumerate(zip(shot.parts(), middles)):
            ts = shot.ts[first:last]
            for i in thin(ts, line, most=max(2, 400 // len(middles))):
                keys.append({"t": round(ts[i], 4), "xy"[shot.axis]: round(shot.place(line[i]) - base, 4)})
            if n + 1 < len(middles):
                # Holds to the last moment, then stands at the next shot's place at once.
                keys.append(dict(keys[-1], t=round(shot.ts[last] - .001, 4)))
    others = [q for q in ({p: v for p, v in key.items() if p in ("t", "opacity", "ease")} for key in shot.clip.get("anim") or [] if isinstance(key, dict)) if "opacity" in q]
    values = dict(fit="cover", scale=1, x=0, y=0, rot=0, layout=None, anim=sorted(others + keys, key=lambda q: q["t"]))
    values["xy"[shot.axis]] = round(base, 4)
    return dict(kind="crop", values=values, lost=lost, speed=round(fastest, 3))


def around(box, aspect, room, grow):
    """A part of the source of this aspect (in shares) around a box, at least ``grow`` times its size, inside the picture."""
    x, y, w, h = box
    height = max(h * grow, w * grow / aspect)
    if room:
        height = max(height, min(1., 1 / aspect))
    height = min(height, 1., 1 / aspect)
    width = height * aspect
    if width < w - 1e-6 or height < h - 1e-6:
        return None
    return [min(max(x + w / 2 - width / 2, 0), 1 - width), min(max(y + h / 2 - height / 2, 0), 1 - height), width, height]


def groups(shot):
    """The hard boxes as (main, small) places: the widest gap across the picture parts them."""
    rows = [p for p in (path(r, shot.at) for r in shot.keep if r["hard"]) if p]
    if len(rows) < 2:
        return None
    best = None
    for k in (0, 1):
        order = sorted(rows, key=lambda b: b[k] + b[k + 2] / 2)
        for i in range(1, len(order)):
            gap = min(b[k] for b in order[i:]) - max(b[k] + b[k + 2] for b in order[:i])
            if best is None or gap > best[0]:
                best = (gap, order[:i], order[i:])

    def one(boxes):
        x, y = min(b[0] for b in boxes), min(b[1] for b in boxes)
        return [x, y, max(b[0] + b[2] for b in boxes) - x, max(b[1] + b[3] for b in boxes) - y]
    a, b = one(best[1]), one(best[2])
    return (a, b) if a[2] * a[3] >= b[2] * b[3] else (b, a)


def panes(shot, kind):
    """The layout of this kind, or None when it does not suit the clip."""
    shape = (shot.W / shot.H) / (shot.w / shot.h)      # a full frame as shares of the source: width over height
    if kind == "full":
        share = min(1., shape)
        tall = min(1., 1 / shape)
        dst = [0, (1 - share) / 2, 1, share] if shape < 1 else [(1 - tall) / 2, 0, tall, 1]
        return dict(kind=kind, panes=[dict(src=[0, 0, 1, 1], dst=dst)], ground=True)
    found = groups(shot)
    if not found:
        return None
    main, small = found
    if kind == "split":
        part = .3 if small[2] * small[3] < .06 else .5
        # The one that is higher in the picture stays on top.
        above = small[1] + small[3] / 2 < main[1] + main[3] / 2
        a = around(main, shape / (1 - part), True, 1.1)
        b = around(small, shape / part, False, 1.35)
        if not a or not b:
            return None
        rows = [dict(src=b, dst=[0, 0, 1, part]), dict(src=a, dst=[0, part, 1, 1 - part])] if above else [dict(src=a, dst=[0, 0, 1, 1 - part]), dict(src=b, dst=[0, 1 - part, 1, part])]
        return dict(kind=kind, panes=rows, ground=False)
    if small[2] * small[3] > .06:
        return None
    a = around(main, shape, True, 1.1)
    grown = [max(0, small[0] - .15 * small[2]), max(0, small[1] - .15 * small[3]), small[2] * 1.3, small[3] * 1.3]
    grown[2], grown[3] = min(grown[2], 1 - grown[0]), min(grown[3], 1 - grown[1])
    if not a:
        return None
    aspect = grown[2] * shot.w / (grown[3] * shot.h)
    width = min(.62, .16 * shot.H * aspect / shot.W)
    height = width * shot.W / aspect / shot.H
    dst = [(1 - width) / 2, .1, width, height]
    # It must not lie on what the crop keeps in the picture.
    top = (main[1] - a[1]) / a[3]
    if top < dst[1] + height and (main[0] - a[0]) / a[2] < dst[0] + width and (main[0] + main[2] - a[0]) / a[2] > dst[0]:
        dst[1] = .74
        if (main[1] + main[3] - a[1]) / a[3] > dst[1]:
            return None
    return dict(kind=kind, panes=[dict(src=a, dst=[0, 0, 1, 1]), dict(src=grown, dst=dst)], ground=False)


def windows(shot, clip, t):
    """The parts of the source a framed clip shows at a clip second."""
    if clip.get("layout"):
        return [p["src"] for p in clip["layout"]["panes"]]
    x = [0., 0., shot.seen[0], shot.seen[1]]
    scale = max(.01, float(clip.get("scale") or 1) * motion.value(clip.get("anim") or [], "scale", t))
    cover = max(shot.W / shot.w, shot.H / shot.h)
    fit = cover if clip.get("fit") == "cover" else min(shot.W / shot.w, shot.H / shot.h)
    for k, (frame, size) in enumerate(((shot.W, shot.w), (shot.H, shot.h))):
        seen = frame / (size * fit * scale)
        move = (float(clip.get("xy"[k]) or 0) + motion.value(clip.get("anim") or [], "xy"[k], t)) / 100
        x[k], x[k + 2] = .5 - move * seen - seen / 2, seen
    return [x]


def check(clip, media, frame):
    """Every frame looked at: the hard boxes that leave the picture, with the first and last clip second."""
    shot, out = Shot(clip, media, frame), {}
    for row in shot.keep:
        if not row["hard"]:
            continue
        for t, source in zip(shot.ts, shot.at):
            box = box_at(row, source)
            if box and not any(box[0] >= v[0] - 2e-3 and box[1] >= v[1] - 2e-3 and box[0] + box[2] <= v[0] + v[2] + 2e-3 and box[1] + box[3] <= v[1] + v[3] + 2e-3 for v in windows(shot, clip, t)):
                found = out.setdefault(row["name"], dict(name=row["name"], start=round(t, 3), end=round(t, 3), frames=0))
                found["end"], found["frames"] = round(t, 3), found["frames"] + 1
    return list(out.values())


def frame_clip(clip, media, frame, layout="auto", aim=None, max_speed=FAST):
    """The clip framed for a format, and what was tried: {clip, layout, tried: [{layout, ok, why}], problems}."""
    shot, tried, best = Shot(clip, media, frame), [], None
    for kind in LAYOUTS if layout == "auto" else (layout,):
        why = ""
        if kind == "crop":
            made = crop(shot, aim)
            values = made["values"]
            if made["lost"]:
                name, t = min(made["lost"].items(), key=lambda q: q[1])
                why = "%s does not fit in the crop at %.1f s" % (name, t)
            elif made["speed"] > max_speed:
                why = "The crop would have to move too fast (%.2f of the picture a second)" % made["speed"]
        else:
            found = panes(shot, kind)
            if found is None:
                tried.append(dict(layout=kind, ok=False, why="Needs two boxes to keep that lie apart" if kind == "split" else "Needs a small box to keep apart from the main one" if kind == "inset" else "Does not fit"))
                continue
            opacity = [{p: v for p, v in key.items() if p in ("t", "opacity", "ease")} for key in clip.get("anim") or [] if isinstance(key, dict) and "opacity" in key]
            values = dict(fit="cover", scale=1, x=0, y=0, rot=0, anim=opacity, layout=checked_layout(found))
        new = deepcopy(clip)
        for key, value in values.items():
            if value is None or (key == "anim" and not value):
                new.pop(key, None)
            else:
                new[key] = value
        problems = check(new, media, frame)
        if problems and not why:
            why = "%s leaves the picture at %.1f s" % (problems[0]["name"], problems[0]["start"])
        tried.append(dict(layout=kind, ok=not why, why=why))
        row = dict(clip=new, layout=kind, problems=problems)
        if not why:
            return dict(row, tried=tried)
        if best is None or len(problems) < len(best["problems"]):
            best = row
    if best is None:
        # A layout was asked for that this clip can't have.
        raise ValueError(tried[-1]["why"])
    return dict(best, tried=tried)


# ---- what moves, for a clip nobody marked ----

GRID = (64, 36)
LOOK = 5  # pictures a second


def movement(raw, axis):
    """Middle of what moves per picture (0..1 across or down), None where nothing does. raw: grey GRID pictures."""
    w, h = GRID
    size, out, last = w * h, [], None
    for at in range(0, len(raw) - size + 1, size):
        now = raw[at:at + size]
        if last is None:
            out.append(None)
        else:
            diff = [abs(a - b) for a, b in zip(now, last)]
            # A camera that moves changes everything a little; what counts sticks out of that.
            floor = sorted(diff)[size * 3 // 4] + 8
            weight = total = 0.
            for i, d in enumerate(diff):
                if d > floor:
                    total += d - floor
                    weight += (d - floor) * ((i % w if axis == 0 else i // w) + .5)
            out.append(weight / total / (w if axis == 0 else h) if total > 60 else None)
        last = now
    if len(out) > 1:
        out[0] = out[1]
    return out


def steady(seen):
    """Gaps filled from the neighbours, single jumps taken out."""
    known = [i for i, v in enumerate(seen) if v is not None]
    if not known:
        return None
    full = [seen[min(known, key=lambda k: abs(k - i))] for i in range(len(seen))] if len(known) < len(seen) else list(seen)
    return [sorted(full[max(0, i - 3):i + 4])[len(full[max(0, i - 3):i + 4]) // 2] for i in range(len(full))]


def aim_of(shot, start, seen):
    """The movement at each of the shot's samples; ``seen`` begins at source second ``start``."""
    line = steady(seen)
    return None if line is None else [line[min(len(line) - 1, max(0, int((at - start) * LOOK)))] for at in shot.at]
# ---- the export: the parts of a clip become one picture as large as the frame, like in ui/versions.js ----

def on_frame(request):
    """A clip with a layout learns how large the frame is that its parts fill."""
    seq = request["sequence"]
    shown = lambda c: bool((c.get("layout") or {}).get("panes")) and c.get("kind") != "text"
    if not any(shown(c) for c in seq.get("clips") or []):
        return request
    frame = [int(request["output"]["width"]), int(request["output"]["height"])]
    return dict(request, sequence=dict(seq, clips=[dict(c, _frame=frame) if shown(c) else c for c in seq["clips"]]))


def in_parts(clip):
    return bool(clip.get("_frame"))


def parts_size(clip, w, h):
    W, H = clip["_frame"]
    wide, high, across, down = shape.canvas(clip, W, H) if shape.changed(clip) else (W, H, 1., 1.)
    fit = (max if clip.get("fit") == "cover" else min)(W / w, H / h)
    return wide, high, across * W / (w * fit), down * H / (h * fit)


def _span(start, size, whole):
    """(first pixel, pixels), rounded at both ends so parts that touch leave no line between them."""
    a = max(0, min(whole - 1, round(start * whole)))
    return a, max(1, min(whole, round((start + size) * whole)) - a)


def ground_filters(W, H):
    """The soft, darker copy behind: 160 x 90 with some more around it, blurred, over the whole frame."""
    k = max(W / 160, H / 90)
    # Only what the frame shows is made large; an even width and an odd height keep the middle in the middle.
    wide, high = min(176, 2 * math.ceil(W / k / 2 + 2)), min(99, 2 * math.ceil(H / k / 2 + 2) + 1)
    # Premultiplied, so what a mask or a green screen took away does not darken what is left.
    return ("format=rgba,premultiply=inplace=1,scale=176:99:flags=area,gblur=sigma=4:steps=3:planes=15,crop=%d:%d:%d:%d:exact=1,scale=%d:%d:flags=bilinear,crop=%d:%d:exact=1,unpremultiply=inplace=1,colorchannelmixer=rr=.6:gg=.6:bb=.6"
            % (wide, high, (176 - wide) // 2, (99 - high) // 2, max(W, round(wide * k)), max(H, round(high * k)), W, H))


def parts(clip, ctx):
    W, H = clip["_frame"]
    sw, sh = int(ctx.media["w"]), int(ctx.media["h"])
    layout = clip["layout"]
    # What comes after this (a crop, moved corners) works on the new picture.
    ctx.media = dict(ctx.media, w=W, h=H)

    def wire(graph, src, dst):
        panes, ground = layout["panes"], bool(layout.get("ground"))
        feeds = [ctx.label() for _ in range(len(panes) + ground)]
        graph.append("[%s]split=%d%s" % (src, len(feeds), "".join("[%s]" % f for f in feeds)))
        below = None
        if ground:
            below = ctx.label()
            graph.append("[%s]%s[%s]" % (feeds.pop(0), ground_filters(W, H), below))
        for n, (feed, pane) in enumerate(zip(feeds, panes)):
            (sx, cw), (sy, ch) = _span(pane["src"][0], pane["src"][2], sw), _span(pane["src"][1], pane["src"][3], sh)
            (x, w), (y, h) = _span(pane["dst"][0], pane["dst"][2], W), _span(pane["dst"][1], pane["dst"][3], H)
            drawn = "[%s]crop=%d:%d:%d:%d:exact=1,scale=%d:%d:flags=bilinear,format=rgba" % (feed, cw, ch, sx, sy, w, h)
            end = dst if n == len(panes) - 1 else ctx.label()
            if below is None:
                graph.append("%s,pad=%d:%d:%d:%d:color=black@0[%s]" % (drawn, W, H, x, y, end))
            else:
                part = ctx.label()
                graph.append("%s[%s]" % (drawn, part))
                graph.append("[%s][%s]overlay=%d:%d:format=auto[%s]" % (below, part, x, y, end))
            below = end
    return [wire]


hooks.prepare(on_frame, order=60)
hooks.layer("source", parts, match=in_parts)
hooks.size(parts_size, match=in_parts)
# The first size that fits counts, and this one takes a crop of the finished picture into account.
hooks._sizes.sort(key=lambda row: row[0] != hooks._key(parts_size))
