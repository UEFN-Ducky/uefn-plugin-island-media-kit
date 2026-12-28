"""Time: speed ramps, reverse, freeze, repeats, and one frame rate for recordings of any rate."""
from __future__ import annotations

import math

from ..edit.fields import Field, register
from ..render import hooks
from . import clock, rates

MAX_POINTS, MAX_HOLDS = 64, 50


def _number(row, key, low, high, what):
    v = row.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not low <= v <= high:
        raise ValueError("%s goes from %g to %g" % (what, low, high))
    return round(v, 4)


def check_ramp(points):
    if not points:
        return []
    if not 2 <= len(points) <= MAX_POINTS:
        raise ValueError("A ramp has 2 to %d points" % MAX_POINTS)
    out = []
    for q in points:
        if not isinstance(q, dict) or (q.get("e") or "linear") not in ("smooth", "linear", "hold"):
            raise ValueError("A ramp point is {t, v, e}, e smooth, linear or hold")
        row = dict(t=_number(q, "t", 0, 1e6, "The time of a ramp point"), v=_number(q, "v", .0005, 2000, "The speed of a ramp point"))
        if q.get("e") and q["e"] != "linear":
            row["e"] = q["e"]
        out.append(row)
    out.sort(key=lambda q: q["t"])
    if any(b["t"] - a["t"] < .001 for a, b in zip(out, out[1:])):
        raise ValueError("Two ramp points can't be at the same time")
    return out


def check_hold(rows):
    if len(rows) > MAX_HOLDS or any(not isinstance(h, dict) for h in rows):
        raise ValueError("A clip has up to %d freezes, each {t, d}" % MAX_HOLDS)
    return sorted((dict(t=_number(h, "t", 0, 1e6, "The time of a freeze"), d=_number(h, "d", .01, 600, "The length of a freeze")) for h in rows),
                  key=lambda h: h["t"])


register("retime", clip=dict(rev=Field(False), ramp=Field([], check=check_ramp), hold=Field([], check=check_hold),
                             sampling=Field("sharp", choices=("sharp", "blend", "flow"))),
         sequence=dict(fps=Field("", choices=rates.CHOICES)))


def _video(clip, ctx):
    from .filters import video   # the audio export imports the hooks this module registers with
    return video(clip, ctx)


def _audio(clip, ctx):
    from .filters import audio
    return audio(clip, ctx)


hooks.timing(clock.retimed, clock.length, clock.source, _video, _audio)


def build(api, core, actions) -> dict:
    from . import tools
    return tools.build(api, core, actions)
