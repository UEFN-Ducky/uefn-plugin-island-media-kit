"""Keyframed motion for any clip (picture, video, motion overlay or title).

A clip's ``anim`` is a list of keys ``{t, x?, y?, scale?, rot?, opacity?, ease?}``: ``t`` is seconds
from the clip's start; ``x``/``y`` are added to the clip's own x/y (percent of the frame), ``scale``
and ``opacity`` multiply the clip's, ``rot`` adds degrees. Between two keys a value eases into the
later key with its ``ease`` (linear, in, out, inOut, back, or its own curve ``bezier(x1,y1,x2,y2)``
like CSS: x is time from 0 to 1, y the way to the new value from -2 to 3); before the first key a
value holds the first, after the last it holds the last. A property no key mentions is left alone.

``anim`` may also be a preset name ("popIn", "slideInLeft", "float", ...) or a list mixing presets
and keys is not allowed: a name expands to keys for that clip's length (``expand``). The panel
(ui/anim.js) and the FFmpeg export (``expression``) evaluate the same curves.
"""
from __future__ import annotations

import math
import re

PROPS = ("x", "y", "scale", "rot", "opacity")
IDENTITY = dict(x=0., y=0., scale=1., rot=0., opacity=1.)
EASES = ("linear", "in", "out", "inOut", "back")
MAX_KEYS = 500
PIECES = 24  # a bezier is this many straight pieces, here, in ui/anim.js and in the export
_BEZIER = re.compile(r"^bezier\(([^,()]+),([^,()]+),([^,()]+),([^,()]+)\)$")
RANGES = dict(x=(-150., 150.), y=(-150., 150.), scale=(0., 6.), rot=(-1440., 1440.), opacity=(0., 1.))


def _presets(length):
    L = max(.2, float(length))
    end = max(.1, L - .45)
    loop = [dict(t=round(i * .9, 3), y=(-1.6 if i % 2 else 1.6), ease="inOut") for i in range(int(min(L, 28) / .9) + 1)]
    pulse = [dict(t=round(i * .5, 3), scale=(1.06 if i % 2 else 1.), ease="out") for i in range(int(min(L, 15) / .5) + 1)]
    return {
        "popIn": [dict(t=0, scale=0, opacity=0), dict(t=.12, opacity=1), dict(t=.45, scale=1, ease="back")],
        "popOut": [dict(t=end, scale=1, opacity=1), dict(t=L, scale=0, opacity=0, ease="in")],
        "fadeIn": [dict(t=0, opacity=0), dict(t=.5, opacity=1, ease="out")],
        "fadeOut": [dict(t=max(0, L - .5), opacity=1), dict(t=L, opacity=0, ease="in")],
        "slideInLeft": [dict(t=0, x=-60, opacity=0), dict(t=.2, opacity=1), dict(t=.6, x=0, ease="out")],
        "slideInRight": [dict(t=0, x=60, opacity=0), dict(t=.2, opacity=1), dict(t=.6, x=0, ease="out")],
        "slideInUp": [dict(t=0, y=40, opacity=0), dict(t=.2, opacity=1), dict(t=.6, y=0, ease="back")],
        "dropIn": [dict(t=0, y=-60), dict(t=.55, y=0, ease="back")],
        "zoomIn": [dict(t=0, scale=1.6, opacity=0), dict(t=.5, scale=1, opacity=1, ease="out")],
        "spinIn": [dict(t=0, rot=-180, scale=0, opacity=0), dict(t=.6, rot=0, scale=1, opacity=1, ease="back")],
        "kenBurns": [dict(t=0, scale=1, x=-2), dict(t=L, scale=1.12, x=2, ease="linear")],
        "float": loop,
        "pulse": pulse,
        "wiggle": [dict(t=round(i * .12, 3), rot=(4 if i % 2 else -4), ease="inOut") for i in range(int(min(L, 3.6) / .12) + 1)] + [dict(t=min(L, 3.72), rot=0)],
    }


PRESET_NAMES = tuple(_presets(1))


def bezier(name):
    """(x1, y1, x2, y2) of a ``bezier(...)`` ease, or None when it is not a valid one."""
    found = _BEZIER.match(name) if isinstance(name, str) else None
    if not found:
        return None
    try:
        p = tuple(float(v) for v in found.groups())
    except ValueError:
        return None
    return p if 0 <= p[0] <= 1 and 0 <= p[2] <= 1 and -2 <= p[1] <= 3 and -2 <= p[3] <= 3 else None


def expand(anim, length=1.):
    """A preset name becomes its keys for a clip ``length`` seconds long; keys pass through."""
    if isinstance(anim, str):
        table = _presets(length)
        if anim not in table:
            raise ValueError("Unknown animation preset. Available: " + ", ".join(PRESET_NAMES) + ".")
        return [dict(k) for k in table[anim][:MAX_KEYS]]
    return anim


def normalize(anim, length=1.):
    """Checked keys sorted by time, or [] to clear (None, [] or "none"). Raises ValueError."""
    if anim is None or anim == "none" or anim == []:
        return []
    anim = expand(anim, length)
    if not isinstance(anim, list) or len(anim) > MAX_KEYS:
        raise ValueError("anim must be a preset name or a list of at most %d keys." % MAX_KEYS)
    out = []
    for key in anim:
        if not isinstance(key, dict) or set(key) - set(PROPS) - {"t", "ease"}:
            raise ValueError("Animation keys take t, x, y, scale, rot, opacity and ease.")
        t = key.get("t")
        if isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t) or not 0 <= t <= 3600:
            raise ValueError("Animation key t must be seconds from the clip start.")
        row = dict(t=round(float(t), 4))
        for prop in PROPS:
            if prop in key:
                v = key[prop]
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                    raise ValueError("Animation %s must be a number." % prop)
                lo, hi = RANGES[prop]
                row[prop] = round(min(hi, max(lo, float(v))), 4)
        ease = key.get("ease", "linear")
        if ease not in EASES:
            curve = bezier(ease)
            if curve is None:
                raise ValueError("Animation ease must be one of " + ", ".join(EASES) + ", or bezier(x1,y1,x2,y2) with x from 0 to 1 and y from -2 to 3.")
            ease = "bezier(" + ",".join(format(round(v, 4) + 0., "g") for v in curve) + ")"
        if ease != "linear":
            row["ease"] = ease
        if len(row) > 1:
            out.append(row)
    out.sort(key=lambda k: k["t"])
    return out


def tracks(anim):
    """{prop: [(t, value, ease)]} for each property some key sets."""
    found = {}
    for key in anim or []:
        for prop in PROPS:
            if prop in key:
                found.setdefault(prop, []).append((float(key["t"]), float(key[prop]), key.get("ease", "linear")))
    return found


def ease(name, k):
    k = min(1., max(0., k))
    if name == "in":
        return k ** 3
    if name == "out":
        return 1 - (1 - k) ** 3
    if name == "inOut":
        return 4 * k ** 3 if k < .5 else 1 - (-2 * k + 2) ** 3 / 2
    if name == "back":
        return 1 + 2.70158 * (k - 1) ** 3 + 1.70158 * (k - 1) ** 2
    return k


def _pieces(prop, t0, v0, t1, v1, name):
    """The way from one key to the next as [(t0, v0, t1, v1, ease)]: one step, or a bezier's straight pieces."""
    if t1 <= t0:
        return []
    p = bezier(name)
    if p is None:
        return [(t0, v0, t1, v1, name)]
    lo, hi = RANGES[prop]
    out, t, v = [], t0, v0
    for i in range(1, PIECES + 1):
        u = i / PIECES
        a, b, c = 3 * (1 - u) * (1 - u) * u, 3 * (1 - u) * u * u, u * u * u
        nt = t0 + (t1 - t0) * (a * p[0] + b * p[2] + c)
        nv = min(hi, max(lo, v0 + (v1 - v0) * (a * p[1] + b * p[3] + c)))
        if i == PIECES:
            nt, nv = t1, v1
        if nt > t:
            out.append((t, v, nt, nv, "linear"))
        t, v = nt, nv
    return out


def value(anim, prop, local):
    """The property's animated value at clip-local seconds ``local`` (identity when not keyed)."""
    points = tracks(anim).get(prop)
    if not points:
        return IDENTITY[prop]
    if local <= points[0][0]:
        return points[0][1]
    for (t0, v0, _), (t1, v1, e1) in zip(points, points[1:]):
        if local < t1:
            for a, va, b, vb, name in _pieces(prop, t0, v0, t1, v1, e1):
                if local < b:
                    return va + (vb - va) * ease(name, (local - a) / (b - a))
            return v1
    return points[-1][1]


def _ease_expr(name, k):
    if name == "in":
        return "pow(%s,3)" % k
    if name == "out":
        return "(1-pow(1-%s,3))" % k
    if name == "inOut":
        return "if(lt(%s,0.5),4*pow(%s,3),1-pow(-2*%s+2,3)/2)" % (k, k, k)
    if name == "back":
        return "(1+2.70158*pow(%s-1,3)+1.70158*pow(%s-1,2))" % (k, k)
    return k


def expression(anim, prop, clock, render=lambda v: format(float(v), ".12g")):
    """FFmpeg expression of the property at clip-local seconds ``clock`` (an expression), or None."""
    points = tracks(anim).get(prop)
    if not points:
        return None
    if len(points) == 1:
        return render(points[0][1])
    # What holds before each time in ``until``; the last one holds from there on. Halving the list keeps
    # the nesting shallow however many keys there are.
    until, hold = [points[0][0]], [render(points[0][1])]
    for (t0, v0, _), (t1, v1, e1) in zip(points, points[1:]):
        for a, va, b, vb, name in _pieces(prop, t0, v0, t1, v1, e1):
            k = "((%s-%s)/%s)" % (clock, render(a), render(b - a))
            until.append(b)
            hold.append("(%s+(%s)*%s)" % (render(va), render(vb - va), _ease_expr(name, k)))
    hold.append(render(points[-1][1]))

    def pick(lo, hi):
        if lo == hi:
            return hold[lo]
        mid = (lo + hi) // 2
        return "if(lt(%s,%s),%s,%s)" % (clock, render(until[mid]), pick(lo, mid), pick(mid + 1, hi))
    return pick(0, len(hold) - 1)


def bounds(anim):
    """Largest scale and whether rotation or opacity move (export sizes its padding from these)."""
    t = tracks(anim)
    smax = max([v for _, v, _ in t.get("scale", [])] + [1.])
    # back easing overshoots by up to ~10 % of the step
    if t.get("scale"):
        smax *= 1.12
        # a bezier goes as far as its handles pull it
        s = t["scale"]
        smax = max([smax] + [q[3] for (t0, v0, _), (t1, v1, e1) in zip(s, s[1:]) if bezier(e1) for q in _pieces("scale", t0, v0, t1, v1, e1)])
    return dict(scale=smax, rot=bool(t.get("rot")), opacity=bool(t.get("opacity")),
                move=bool(t.get("x") or t.get("y")), size=bool(t.get("scale")))
