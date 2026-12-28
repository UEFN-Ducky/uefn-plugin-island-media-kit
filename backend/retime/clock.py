"""The clock of a clip with a ramp, reversed or with a freeze. ui/retime.js has the same one for the preview.

    rev   True                    plays from out to in
    ramp  [{t, v, e}]             t: source seconds, v: times the clip's speed, e: the way to the next point,
                                  "smooth", "hold" (jump) or none (straight)
    hold  [{t, d}]                the picture at source second t stands still for d seconds

Between two points the speed runs straight over the source, so the time a stretch takes and the source second
after a given time are exact formulas. A smooth stretch is SMOOTH straight ones."""
from __future__ import annotations

from functools import lru_cache
import math
from typing import NamedTuple

SMOOTH = 16
SPEED = (.05, 100.)
EDGE = .001
INF = float("inf")


class Piece(NamedTuple):
    p: float    # seconds into the clip
    d: float    # how long
    a: float    # source from
    b: float    # source to; below a while it runs backwards
    va: float   # speed at a; 0 stands still
    vb: float


def retimed(clip):
    return clip.get("kind") != "text" and bool(clip.get("rev") or clip.get("ramp") or clip.get("hold") or (clip.get("sampling") or "sharp") != "sharp")


def _curve(ramp, speed):
    def v(q):
        return max(SPEED[0], min(SPEED[1], speed * q))
    if not ramp:
        return [(-INF, INF, v(1), v(1))]
    out = [(-INF, ramp[0][0], v(ramp[0][1]), v(ramp[0][1]))]
    for (t0, v0, how), (t1, v1, _) in zip(ramp, ramp[1:]):
        if not t1 > t0:
            continue
        if how == "hold":
            out.append((t0, t1, v(v0), v(v0)))
            continue
        n = SMOOTH if how == "smooth" else 1

        def at(u):
            return v(v0 + (v1 - v0) * (u * u * (3 - 2 * u) if n > 1 else u))
        out += [(t0 + (t1 - t0) * k / n, t0 + (t1 - t0) * (k + 1) / n, at(k / n), at((k + 1) / n)) for k in range(n)]
    out.append((ramp[-1][0], INF, v(ramp[-1][1]), v(ramp[-1][1])))
    return out


def _mix(row, s):
    a, b, va, vb = row
    return va if va == vb else va + (vb - va) * (s - a) / (b - a)


def _took(span, va, vb):
    x = math.log(vb / va)
    return span / va * (1 if abs(x) < 1e-9 else x / math.expm1(x))


@lru_cache(maxsize=256)
def _pieces(begin, stop, speed, rev, ramp, hold):
    holds = sorted((max(begin, min(stop, t)), d) for t, d in hold if d > 0 and begin - 1e-6 <= t <= stop + 1e-6)
    rows, n = [], 0

    def still(t, d):
        rows.append((t, t, 0., 0., d))
    for row in _curve(ramp, speed):
        a, b = max(row[0], begin), min(row[1], stop)
        if not b > a:
            continue

        def run(x, y):
            if y > x:
                va, vb = _mix(row, x), _mix(row, y)
                rows.append((x, y, va, vb, _took(y - x, va, vb)))
        while n < len(holds) and holds[n][0] < b:
            run(a, holds[n][0])
            a = holds[n][0]
            still(*holds[n])
            n += 1
        run(a, b)
    for t, d in holds[n:]:
        still(t, d)
    if rev:
        rows = [(b, a, vb, va, d) for a, b, va, vb, d in reversed(rows)]
    out, p = [], 0.
    for a, b, va, vb, d in rows:
        out.append(Piece(p, d, a, b, va, vb))
        p += d
    return tuple(out)


def pieces(clip):
    """What plays, in playing order."""
    ramp = tuple(sorted((float(q["t"]), float(q["v"]), q.get("e") or "") for q in clip.get("ramp") or []))
    hold = tuple((float(h["t"]), float(h["d"])) for h in clip.get("hold") or [])
    return _pieces(float(clip["in"]), float(clip["out"]), float(clip.get("speed") or 1), bool(clip.get("rev")), ramp, hold)


def length(clip):
    last = pieces(clip)[-1]
    return last.p + last.d


def bend(q):
    """How fast the speed itself changes in a piece, per second of the clip."""
    return 0. if q.a == q.b else (q.vb - q.va) / abs(q.b - q.a)


def piece_at(clip, p):
    rows = pieces(clip)
    low, high = 0, len(rows) - 1
    while low < high:
        mid = (low + high + 1) // 2
        low, high = (mid, high) if rows[mid].p <= p else (low, mid - 1)
    return rows[low]


def source(clip, p):
    """The source second that plays p seconds into the clip."""
    q = piece_at(clip, p)
    u, k = max(0., min(q.d, p - q.p)), bend(q)
    go = q.va * u if abs(k) < 1e-9 else q.va * math.expm1(k * u) / k
    return min(q.b, q.a + go) if q.b >= q.a else max(q.b, q.a - go)


def rate(clip, p):
    """Speed at p, below zero while it runs backwards, 0 while it stands still."""
    q = piece_at(clip, p)
    return q.va * math.exp(bend(q) * max(0., min(q.d, p - q.p))) * (-1 if clip.get("rev") else 1) if q.va else 0.


def when(clip, s):
    """Seconds into the clip where source second s plays; at a freeze, where the freeze starts."""
    for q in pieces(clip):
        low, high = min(q.a, q.b), max(q.a, q.b)
        if s < low - 1e-9 or s > high + 1e-9:
            continue
        if not q.va:
            return q.p
        go, k = max(0., min(high - low, abs(s - q.a))), bend(q)
        return q.p + min(q.d, go / q.va if abs(k) < 1e-9 else math.log1p(k * go / q.va) / k)
    return 0. if (s < float(clip["in"])) != bool(clip.get("rev")) else length(clip)


def speed_at(clip, s):
    """The speed the curve has at source second s."""
    ramp = tuple(sorted((float(q["t"]), float(q["v"]), q.get("e") or "") for q in clip.get("ramp") or []))
    rows = _curve(ramp, float(clip.get("speed") or 1))
    return _mix(next((r for r in rows if s < r[1]), rows[-1]), s)


def cut(clip, p):
    """The two parts of a clip cut p seconds in, as patches: what plays before, what plays after. Together they
    play what the clip played; a freeze that is cut goes on in the second one."""
    begin, stop = float(clip["in"]), float(clip["out"])
    s = max(begin + EDGE, min(stop - EDGE, source(clip, p)))
    first, second = [], []
    for h in clip.get("hold") or []:
        if not begin - 1e-6 <= h["t"] <= stop + 1e-6:
            continue
        at = when(clip, h["t"])
        if at + h["d"] <= p + 1e-6:
            first.append(h)
        elif at >= p - 1e-6:
            second.append(h)
        else:
            first.append(dict(h, d=p - at))
            second.append(dict(h, d=at + h["d"] - p))
    low, high = {"in": begin, "out": s}, {"in": s, "out": stop}
    one, two = (high, low) if clip.get("rev") else (low, high)
    return tuple(dict(edges, hold=[dict(h, t=max(edges["in"], min(edges["out"], h["t"]))) for h in held])
                 for edges, held in ((one, first), (two, second)))
