"""A transition over a cut with real frames of both clips: where it sits, what each side has to lend, and the
widened clips the preview and the export draw. ui/transitions.js does the same sums (planOf, widen).

Handles are the unused source before a clip's in point and after its out point. Nothing on the timeline moves:
only the picture and sound around the cut overlap. Lengths are whole frames."""
from __future__ import annotations

import copy
import math

from .library import LOOKS

ALIGNS = ("start", "center", "end")
DIPS = ("dipBlack", "dipWhite")
TOUCH = .05         # clips closer than this share a cut
ROOM = .06          # what a clip keeps of itself outside its transitions
FREE = 3600.        # stills and titles never run out of frames
MOVING_OUT = ("push", "whip", "pixelate") + tuple(name for name, look in LOOKS.items() if "out" in look)


def _speed(c):
    return float(c.get("speed") or 1)


def _length(c):
    return (float(c["out"]) - float(c["in"])) / _speed(c)


def _end(c):
    return float(c["start"]) + _length(c)


def _frames(seconds, fps):
    return max(0, int(math.floor(seconds * fps + 1e-3)))


def _floor(value):
    # Just below the frame, never above: the export rounds a clip's start up to the next frame.
    return math.floor(value * 1e9 + 1e-3) / 1e9


def aligned(clip):
    return clip.get("transAlign") in ALIGNS and (clip.get("trans") or "none") != "none"


def is_still(clip, media):
    return clip.get("kind") == "text" or (media.get(clip.get("mediaId")) or {}).get("kind") == "image"


def handles(clip, media):
    """Seconds on the timeline a clip can lend before its start and after its end."""
    from ..render import hooks
    if hooks.clock_of(clip):
        return 0., 0.       # a ramp, reverse or freeze ends where it ends
    if is_still(clip, media):
        moving = clip.get("kind") == "text" and (clip.get("effect") in ("slow", "crash") or clip.get("tanim"))
        return (0., 0.) if moving else (FREE, FREE)
    row = media.get(clip.get("mediaId")) or {}
    if row.get("kind") not in ("video", "audio") or not row.get("duration"):
        return 0., 0.
    return max(0., float(clip["in"])) / _speed(clip), max(0., float(row["duration"]) - float(clip["out"])) / _speed(clip)


def before(align, n):
    """Frames of an n-frame transition that lie before the cut."""
    return 0 if align == "start" else n if align == "end" else n // 2


def fits(align, n, dip, head, tail, room_a, room_b):
    pre = before(align, n)
    post = n - pre
    if pre > room_a or post > room_b:
        return False
    if dip:
        # Each clip only shows on its own side of the full colour, so it lends less.
        half = n // 2
        return max(0, half - pre) <= tail and max(0, pre - half) <= head
    return pre <= head and post <= tail


def longest(align, dip, head, tail, room_a, room_b):
    low, high = 0, room_a + room_b
    while low < high:
        n = (low + high + 1) // 2
        if fits(align, n, dip, head, tail, room_a, room_b):
            low = n
        else:
            high = n - 1
    return low


def cuts(clips, media, fps):
    """One row per aligned transition that has a clip before it, in timeline order."""
    fps, rows = float(fps), []
    tracks = {}
    for c in clips:
        tracks.setdefault(c.get("track"), []).append(c)
    for on in tracks.values():
        on = sorted(on, key=lambda c: float(c["start"]))
        used = 0
        for prev, c in zip([None] + on, on):
            busy, used = used, 0
            name = c.get("trans") or "none"
            if not aligned(c):
                used = _frames(float(c.get("transDur") or .5), fps) if name != "none" else 0
                continue
            if prev is None or abs(_end(prev) - float(c["start"])) >= TOUCH:
                continue
            gap = float(c["start"]) - _end(prev)
            head, tail = _frames(handles(c, media)[0], fps), _frames(handles(prev, media)[1] - gap, fps)
            room_a = max(0, _frames(_length(prev) - ROOM, fps) - busy)
            room_b = _frames(_length(c) - ROOM, fps)
            args = (name in DIPS, head, tail, room_a, room_b)
            want = max(1, int(math.floor(float(c.get("transDur") or .5) * fps + .5)))
            most = {a: longest(a, *args) for a in ALIGNS}
            n = min(want, most[c["transAlign"]])
            pre = before(c["transAlign"], n)
            used = n - pre
            rows.append(dict(clip=c, previous=prev, name=name, align=c["transAlign"], want=want, frames=n,
                             before=pre, after=n - pre, head=head, tail=tail, longest=most, fps=fps))
    return rows


def _shift_keys(owner, seconds):
    keys = owner.get("anim")
    if isinstance(keys, list):
        owner["anim"] = [dict(k, t=float(k["t"]) + seconds) if isinstance(k, dict) and "t" in k else k for k in keys]


def _start_at(clip, start, media):
    """Move a clip's first frame along its own source; what was at a second of the timeline stays there."""
    d = start - float(clip["start"])
    if is_still(clip, media):
        clip["out"] = float(clip["out"]) - d * _speed(clip)
    else:
        clip["in"] = max(0., _floor(float(clip["in"]) + d * _speed(clip)))
    clip["start"] = max(0., _floor(start))
    _shift_keys(clip, -d)
    for fx in clip.get("fx") or []:
        for key in ("start", "end"):
            if isinstance(fx.get(key), (int, float)) and fx[key] > 0:
                fx[key] = max(0., fx[key] - d)
        _shift_keys(fx, -d)


def _end_at(clip, end):
    clip["out"] = _floor(float(clip["in"]) + (end - float(clip["start"])) * _speed(clip))


def widen(clips, media, fps):
    """The clips as they are drawn and heard: both sides of each aligned cut reach over it. The same list comes
    back when nothing is aligned. The transition takes the place of the fades and the outro at its cut."""
    rows = [r for r in cuts(clips, media, fps)]
    if not any(aligned(c) for c in clips):
        return clips
    out = [copy.deepcopy(c) if aligned(c) or any(r["previous"] is c for r in rows) else c for c in clips]
    made = {id(old): new for old, new in zip(clips, out)}
    planned = {id(r["clip"]) for r in rows}
    for old, new in zip(clips, out):
        if aligned(old):
            new.pop("transAlign")
            new["_real"] = True
            if id(old) in planned:
                new["trans"] = "none"       # a hard cut unless a frame fits below
    for r in rows:
        n = r["frames"]
        if not n:
            continue
        a, b = made[id(r["previous"])], made[id(r["clip"])]
        cut, step = float(r["clip"]["start"]), 1 / r["fps"]
        begin, sound = cut - r["before"] * step, b.get("transAudio") or "power"
        b.update(trans=r["name"], fadeIn=0)
        a.update(fadeOut=0, transOut="none")
        if r["name"] in DIPS:
            half = n // 2
            middle = begin + half * step
            _end_at(a, middle)
            _start_at(b, middle, media)
            b["transDur"] = (n - half) * step
            if half:
                a.update(transOut=r["name"], transOutDur=half * step)
                if sound != "cut":
                    a["_xout"] = dict(at=begin - float(a["start"]), d=half * step, curve=sound)
            if sound != "cut":
                b["_xin"] = dict(at=0., d=(n - half) * step, curve=sound)
            continue
        _end_at(a, begin + n * step)
        _start_at(b, begin, media)
        b["transDur"] = n * step
        if r["name"] in MOVING_OUT:
            a["_exit"] = {k: b[k] for k in ("transDir", "transEase") if b.get(k)}
            a["_exit"].update(name=r["name"], at=begin - float(a["start"]), d=n * step)
            a["transOut"] = "exit"
        if sound == "cut":
            # Both pictures overlap, each sound stops or starts at the cut itself (a 10 ms ramp, no click).
            a["_xout"] = dict(at=max(0., cut - float(a["start"]) - .005), d=.01, curve="linear")
            b["_xin"] = dict(at=max(0., cut - begin - .005), d=.01, curve="linear")
        else:
            a["_xout"] = dict(at=begin - float(a["start"]), d=n * step, curve=sound)
            b["_xin"] = dict(at=0., d=n * step, curve=sound)
    return out


def expand(request):
    """The render request with its aligned transitions laid over their cuts; the same object when there are none."""
    from fractions import Fraction
    clips = request["sequence"].get("clips") or []
    if not any(aligned(c) for c in clips):
        return request
    media = {m["id"]: m for m in request["media"]}
    return dict(request, sequence=dict(request["sequence"], clips=widen(clips, media, Fraction(str(request["output"]["fps"])))))
