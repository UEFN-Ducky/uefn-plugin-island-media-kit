"""A retimed clip in the export: ffmpeg filters that put its frames and its sound at their time in the clip."""
from __future__ import annotations

import math

from ..media.export_audio import SR, _tempo
from ..render import hooks
from . import clock

TIE = 6e-5           # a freeze is stored to four decimals; the frame it was set on belongs to it
REVERSE_BYTES = 6 << 30
FADE = SR // 100     # 10 ms from one stretch of sound to the next
STEP = 1.06          # sound runs at one speed while the ramp stays within 6 %
SHORT = .12
FLOW = "mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"


def _clip_time(clip, num):
    """Seconds into the clip for the frame at source second T, as an ffmpeg expression."""
    runs = sorted((q for q in clock.pieces(clip) if q.va), key=lambda q: min(q.a, q.b))
    parts, low = [], min(runs[0].a, runs[0].b)

    def edge(q, at_low):
        first = (q.a <= q.b) == at_low
        return (q.p if first else q.p + q.d), (q.va if first else q.vb)
    p, v = edge(runs[0], True)
    way = -1 if clip.get("rev") else 1
    # The frame before the cut is on screen until the next one comes.
    parts.append("if(lt(T," + num(low) + ")," + num(p) + "+(T-" + num(low) + ")*" + num(way / v) + ",0)")
    start = "gte(T," + num(low) + ")"
    for q in runs:
        high = max(q.a, q.b) + TIE
        go, k = ("(T-" + num(q.a) + ")" if way > 0 else "(" + num(q.a) + "-T)"), clock.bend(q)
        took = go + "/" + num(q.va) if abs(k) < 1e-9 else "log(1+" + go + "*" + num(k / q.va) + ")/" + num(k)
        parts.append("if(" + start + "*lte(T," + num(high) + ")," + num(q.p) + "+" + took + ",0)")
        start = "gt(T," + num(high) + ")"
    parts.append("if(" + start + "," + num(edge(runs[-1], False)[0]) + ",0)")
    while len(parts) > 1:   # in groups: ffmpeg refuses a long chain of sums
        parts = ["(" + "+".join(parts[i:i + 8]) + ")" for i in range(0, len(parts), 8)]
    return parts[0]


def shown(clip, ctx):
    """(seconds, frames) of the clip that this export shows; one frame more than fits, for a fractional start."""
    a = max(ctx.origin, float(clip["start"]))
    b = min(ctx.origin + ctx.extent, float(clip["start"]) + ctx.length)
    return b - a, math.ceil((b - a) * float(ctx.fps) - 1e-9) + 1


def blended(clip):
    """In-between pictures would melt a freeze into the frame after it, so a clip with one keeps whole frames."""
    how = clip.get("sampling") or "sharp"
    return "sharp" if clip.get("hold") else how


def video(clip, ctx):
    if (ctx.media or {}).get("kind") == "image":
        return ["settb=AVTB", "setpts=PTS-STARTPTS", "tpad=stop_mode=clone:stop_duration=" + ctx.num(ctx.length)]
    num, fps = ctx.num, str(ctx.fps)
    _, frames = shown(clip, ctx)
    at = _clip_time(clip, num)
    rev, steps = bool(clip.get("rev")), []
    if rev:
        # Frames are put in the order they are stored, counted from the last one shown, thinned out to the frame
        # rate of the export and only then turned around: turning them around keeps them all in memory.
        w, h = int(ctx.media["w"]), int(ctx.media["h"])
        fit = max(ctx.w / w, ctx.h / h) * max(1., float(clip.get("scale") or 1))
        if fit < .75 and not hooks.touched(clip):
            w, h = max(2, round(w * fit / 2) * 2), max(2, round(h * fit / 2) * 2)
            steps.append("scale=" + str(w) + ":" + str(h) + ":flags=bilinear")
        if frames * w * h * 1.5 > REVERSE_BYTES:
            raise ValueError("A reversed clip is too long to export at this size: %d s need more than %d GB of memory. Make it shorter "
                             "or run it faster." % (round(ctx.length), REVERSE_BYTES >> 30))
        at = num(ctx.local + (frames - 1) / float(ctx.fps)) + "-" + at
    else:
        at = at + "-" + num(ctx.local)
    # Two microseconds early: a frame that belongs on a frame of the export must not round up to the next one.
    steps += ["settb=AVTB", "setpts='(" + at + "-0.000002)/TB'"]
    how = blended(clip)
    if how != "sharp" and min(ctx.media["w"], ctx.media["h"]) >= 32:   # ffmpeg's smallest
        steps.append("minterpolate=fps=" + fps + ":" + ("mi_mode=blend" if how == "blend" else FLOW))
    steps += ["fps=" + fps + ":round=up:start_time=0", "tpad=stop_mode=clone:stop=" + str(frames), "trim=end_frame=" + str(frames)]
    return steps + (["reverse"] if rev else [])


def stretches(clip, begin, stop):
    """The sound between two clip seconds in stretches of one speed: [(from, to, joins the one before)]."""
    runs = []
    for q in clock.pieces(clip):
        a, b = max(begin, q.p), min(stop, q.p + q.d)
        if not q.va or b - a < 1e-6:
            continue
        last = runs[-1] if runs else None
        if last and abs(last[1] - a) < 1e-6 and abs(last[2] - q.va) < 1e-6 * q.va:
            last[1], last[2] = b, q.vb
        else:
            runs.append([a, b, q.vb])   # a jump in speed or a freeze starts a new run
    out = []
    for a, b, _ in runs:
        while b - a > 1e-6:
            end = b
            while end - a > SHORT:
                speeds = [abs(clock.rate(clip, a + (end - a) * i / 12 * .999999)) or 1e-6 for i in range(13)]
                if max(speeds) <= min(speeds) * STEP:
                    break
                end = a + (end - a) / 2
            if b - end < SHORT / 2:
                end = b
            out.append((a, end, bool(out) and abs(out[-1][1] - a) < 1e-6))
            a = end
    return out


def audio(clip, ctx):
    """Stretches of one speed each, laid at their exact sample with a short crossfade, so sound can't drift from the
    picture. The pitch stays; a freeze is silent."""
    num, first = ctx.num, float(clip["in"])
    parts = stretches(clip, ctx.local, ctx.local + ctx.samples / SR)
    if not parts:
        return ["volume=0"]

    def filters(i):
        a, b, joined = parts[i]
        tail = FADE if i + 1 < len(parts) and parts[i + 1][2] else 0
        at, size = round((a - ctx.local) * SR), round((b - ctx.local) * SR) - round((a - ctx.local) * SR) + tail
        s0, s1 = sorted((clock.source(clip, a), clock.source(clip, b)))
        tempo = max(clock.SPEED[0], min(clock.SPEED[1], (s1 - s0) / (b - a)))
        more = (tail / SR + .15) * tempo
        low, high = (max(0., s0 - first - more), s1 - first) if clip.get("rev") else (s0 - first, s1 - first + more)
        steps = ["atrim=start=" + num(low) + ":end=" + num(high)]
        steps += ["areverse"] if clip.get("rev") else []
        steps += ["asetpts=N/SR/TB", *_tempo(tempo), "apad=whole_len=" + str(size), "atrim=end_sample=" + str(size)]
        if joined:
            steps.append("afade=t=in:ss=0:ns=" + str(FADE) + ":curve=tri")
        if tail:
            steps.append("afade=t=out:ss=" + str(size - FADE) + ":ns=" + str(FADE) + ":curve=tri")
        return steps + (["adelay=" + str(at) + "S:all=1"] if at else [])
    if len(parts) == 1:
        return filters(0)

    def wire(graph, src, dst):
        ins, outs = [ctx.label() for _ in parts], [ctx.label() for _ in parts]
        graph.append("[" + src + "]asplit=" + str(len(parts)) + "".join("[" + s + "]" for s in ins))
        for i, (a, b) in enumerate(zip(ins, outs)):
            graph.append("[" + a + "]" + ",".join(filters(i)) + "[" + b + "]")
        graph.append("".join("[" + s + "]" for s in outs) + "amix=inputs=" + str(len(outs)) + ":duration=longest:normalize=0[" + dst + "]")
    return [wire]
