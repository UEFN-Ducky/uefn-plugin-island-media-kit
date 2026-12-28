"""Clip -> track -> bus -> master, as ui/mixer.js plays it. compile_audio (media/export_audio.py) asks here for the
shape of a clip's volume and, only when a video uses the mixer, for the way its clips come together; without it the
export is the same as ever. Solo is for listening and changes no export."""
from __future__ import annotations

import math

from ..edit.fields import Field, register
from ..render import hooks
from . import duck, inserts

FLOOR, TOP = -60, 24          # dB; at the floor there is silence
BUSES = ("dialogue", "music", "game", "effects")
CURVES = ("linear", "equal", "s", "slow")
MAX_POINTS = 500
SOFT = .004                   # seconds a hard cut fades with softCuts
STRIP = dict(gainDb=(0, FLOOR, TOP), pan=(0, -1, 1))


def amp(db):
    return 0. if db <= FLOOR else 10 ** (db / 20)


def points_checked(value):
    if not isinstance(value, list) or len(value) > MAX_POINTS:
        raise ValueError("gainEnv is a list of at most %d points" % MAX_POINTS)
    out = []
    for row in value:
        t, db = (row.get("t"), row.get("db")) if isinstance(row, dict) else (None, None)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in (t, db)) or not FLOOR <= db <= TOP or t < 0:
            raise ValueError("A volume point is {t: second of the source, db: %d to %d}" % (FLOOR, TOP))
        out.append(dict(t=t, db=db))
    return sorted(out, key=lambda k: k["t"])


def strip_checked(value, switches):
    allowed = set(STRIP) | {"inserts"} | ({"mute", "solo"} if switches else set())
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError("A strip has " + ", ".join(sorted(allowed)))
    out = {}
    for name, (default, lo, hi) in STRIP.items():
        number = value.get(name, default)
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not lo <= number <= hi:
            raise ValueError("%s goes from %s to %s" % (name, lo, hi))
        if number != default:
            out[name] = number
    for name in ("mute", "solo"):
        if value.get(name) not in (None, True, False):
            raise ValueError(name + " must be true or false")
        if value.get(name):
            out[name] = True
    rows = inserts.checked(value.get("inserts") or [])
    if rows:
        out["inserts"] = rows
    return out


def checked(value):
    """The sequence's audio settings, without anything that is at its default."""
    if set(value) - {"tracks", "buses", "duck", "softCuts", "loudness"}:
        raise ValueError("audio has tracks, buses, duck, softCuts and loudness")
    out = {}
    for group in ("tracks", "buses"):
        rows = {}
        for key, strip in (value.get(group) or {}).items():
            if group == "buses" and key not in BUSES + ("master",):
                raise ValueError("The buses are " + ", ".join(BUSES) + " and master")
            strip = strip_checked(strip, group == "buses" and key != "master")
            if strip:
                rows[key] = strip
        if rows:
            out[group] = rows
    if value.get("duck"):
        out["duck"] = duck.checked(value["duck"], BUSES)
    if value.get("softCuts"):
        out["softCuts"] = True
    level = value.get("loudness")
    if level:
        if not isinstance(level, dict) or set(level) - {"off", "lufs", "peak"}:
            raise ValueError("loudness is {off: true} or {lufs, peak}")
        lufs, peak = level.get("lufs", -14), level.get("peak", -1.5)
        if not -40 <= lufs <= -5 or not -9 <= peak <= 0:
            raise ValueError("loudness goes from -40 to -5 LUFS with a peak of -9 to 0 dB")
        out["loudness"] = dict(off=True) if level.get("off") else dict(lufs=lufs, peak=peak)
    return out


register("mixer", clip=dict(gainDb=Field(0, FLOOR, TOP), pan=Field(0, -1, 1), inserts=Field([], check=inserts.checked), gainEnv=Field([], check=points_checked),
                            fadeInCurve=Field("linear", choices=CURVES), fadeOutCurve=Field("linear", choices=CURVES)),
         sequence=dict(audio=Field({}, check=checked)))


def in_use(seq):
    """Whether this video goes through tracks and buses at all."""
    a = seq.get("audio") or {}
    return bool(a.get("tracks") or a.get("buses") or a.get("duck") or any(l.get("bus") for l in seq.get("lanes") or [])
                or any(c.get("pan") or c.get("inserts") for c in seq.get("clips") or []))


def bus_of(lane, clips, media):
    """The chosen bus, or: voice-over is dialogue, a track with video is the game, the rest is music."""
    if lane.get("bus") in BUSES:
        return lane["bus"]
    rows = [media[c["mediaId"]] for c in clips if c.get("track") == lane["id"] and c.get("mediaId") in media]
    if lane.get("vo") or any(isinstance(m.get("vo"), dict) for m in rows):
        return "dialogue"
    return "game" if any(m.get("kind") == "video" for m in rows) or (lane.get("main") and not rows) else "music"


def line(points, x, num):
    """An expression for straight lines through [(x, y)], flat outside. A tree, so long curves stay quick."""
    rows = []
    for px, py in points:
        if rows and px <= rows[-1][0] + 1e-9:
            rows[-1] = (rows[-1][0], py)
        else:
            rows.append((px, py))

    def piece(i):
        (x0, y0), (x1, y1) = rows[i], rows[i + 1]
        return num(y0) if y0 == y1 else "(%s+%s*(%s-%s))" % (num(y0), num((y1 - y0) / (x1 - x0)), x, num(x0))

    def part(lo, hi):
        if lo == hi:
            return piece(lo)
        mid = (lo + hi + 1) // 2
        return "if(lt(%s,%s),%s,%s)" % (x, num(rows[mid][0]), part(lo, mid - 1), part(mid, hi))
    if len(rows) == 1:
        return num(rows[0][1])
    return "if(lt(%s,%s),%s,if(gte(%s,%s),%s,%s))" % (x, num(rows[0][0]), num(rows[0][1]), x, num(rows[-1][0]), num(rows[-1][1]), part(0, len(rows) - 2))


def loud(db):
    """dB (an expression) as a factor, silence at the floor."""
    return "(0*st(0,%s)+if(lte(ld(0),%d),0,pow(10,ld(0)/20)))" % (db, FLOOR)


def env_at(env, t):
    if t <= env[0]["t"]:
        return env[0]["db"]
    for a, b in zip(env, env[1:]):
        if t < b["t"]:
            return a["db"] + (b["db"] - a["db"]) * (t - a["t"]) / (b["t"] - a["t"])
    return env[-1]["db"]


def curved(name, x):
    """A fade that has come as far as x (0 to 1), in the clip's shape."""
    return {"equal": "sin(%s*PI/2)", "s": "(0.5-0.5*cos(%s*PI))", "slow": "pow(%s,2)"}.get(name, "%s") % x


def clip_volume(clip, length, local, num):
    """What a clip's own gain and volume points add to its volume, as factors; "" when there are none."""
    out = ""
    if clip.get("gainDb"):
        out += "*" + num(amp(clip["gainDb"]))
    env = clip.get("gainEnv")
    if env:
        p = "(n/48000+" + num(local) + ")"
        if hooks.clock_of(clip) is None:
            rows = [((k["t"] - clip["in"]) / clip["speed"], k["db"]) for k in env]
        else:
            # On a ramp or in reverse the points are looked up through the clip's own clock.
            steps = min(2000, max(2, math.ceil(length * 25)))
            rows = [(length * i / steps, env_at(env, hooks.source_at(clip, length * i / steps))) for i in range(steps + 1)]
            rows = [r for i, r in enumerate(rows) if i in (0, len(rows) - 1) or not rows[i - 1][1] == r[1] == rows[i + 1][1]]
        out += "*" + loud(line(rows, p, num))
    return out


def soft_edges(clip, clips, length, local, num):
    """A few milliseconds of fade where a clip starts or ends hard; not where one recording simply goes on."""
    def goes_on(a, b):
        return (a.get("mediaId") == b.get("mediaId") and a.get("track") == b.get("track") and a.get("speed", 1) == b.get("speed", 1)
                and hooks.clock_of(a) is None and hooks.clock_of(b) is None and abs(a["out"] - b["in"]) < .002
                and abs(a["start"] + hooks.clip_length(a) - b["start"]) < .002)
    p, out, short = "(n/48000+" + num(local) + ")", "", min(SOFT, length / 4)
    if not clip.get("fadeIn") and not any(goes_on(c, clip) for c in clips if c is not clip):
        out += "*min(1,max(0,%s/%s))" % (p, num(short))
    if not clip.get("fadeOut") and not any(goes_on(clip, c) for c in clips if c is not clip):
        out += "*min(1,max(0,(%s-%s)/%s))" % (num(length), p, num(short))
    return out


def panned(pan, num):
    """A stereo sound moved to a side: what leaves one ear goes to the other (as the browser's StereoPanner does)."""
    if not pan:
        return []
    x = (pan + 1 if pan < 0 else pan) * math.pi / 2
    left, right = math.cos(x), math.sin(x)
    return ["pan=stereo|c0=c0+%s*c1|c1=%s*c1" % (num(left), num(right)) if pan < 0 else "pan=stereo|c0=%s*c0|c1=c1+%s*c0" % (num(left), num(right))]


def clip_filters(clip, ctx):
    return inserts.filters(clip.get("inserts"), ctx) + panned(clip.get("pan"), ctx.num)


def mix(graph, placed, request, ctx):
    """Bring the clips together: placed is [(clip, label)], each already at its place in time. Returns the label of
    the finished mix, or "" when nothing is left to hear."""
    seq, num = request["sequence"], ctx.num
    a, lanes, clips = seq.get("audio") or {}, seq["lanes"], seq["clips"]
    media = {m["id"]: m for m in request["media"]}
    to = {l["id"]: bus_of(l, clips, media) for l in lanes}

    def together(labels, strip, extra=()):
        if strip.get("mute") or strip.get("gainDb", 0) <= FLOOR:
            graph.extend("[%s]anullsink" % x for x in labels)  # ffmpeg wants every end taken up
            return ""
        if not labels:
            return ""
        whole = "apad=whole_len=%d,atrim=end_sample=%d" % (ctx.samples, ctx.samples)  # so an echo can ring out
        joined, out = ctx.label(), ctx.label()
        graph.append("".join("[%s]" % x for x in labels) + ("amix=inputs=%d:duration=longest:normalize=0," % len(labels) if len(labels) > 1 else "") + whole + "[" + joined + "]")
        steps = inserts.filters(strip.get("inserts"), ctx)
        if strip.get("gainDb"):
            steps.append("volume=%s:precision=float" % num(amp(strip["gainDb"])))
        hooks.chain(graph, joined, [*steps, *extra, *panned(strip.get("pan"), num), "atrim=end_sample=%d" % ctx.samples], out, ctx.label)
        return out

    tracks = {}
    for l in lanes:
        out = together([label for clip, label in placed if clip["track"] == l["id"]], (a.get("tracks") or {}).get(l["id"]) or {})
        if out:
            tracks.setdefault(to[l["id"]], []).append(out)
    buses, down = [], a.get("duck")
    for bus in BUSES:
        extra = []
        if down and bus == down.get("bus", "music"):
            dip = duck.curve([c for c, _ in placed if to[c["track"]] == "dialogue"], down)
            if dip:
                gain = loud(line(dip, "(n/48000+" + num(ctx.origin) + ")", num))
                extra = ["aeval=exprs='val(0)*%s|val(1)*%s'" % (gain, gain)]
        buses.append(together(tracks.get(bus, []), (a.get("buses") or {}).get(bus) or {}, extra))
    return together([b for b in buses if b], (a.get("buses") or {}).get("master") or {})


def loudness(request, wanted):
    """The level the export is brought to: the video's own setting before the one of the file kind."""
    own = (request["sequence"].get("audio") or {}).get("loudness")
    if not own:
        return wanted
    return None if own.get("off") else dict(integrated=own["lufs"], true_peak=own["peak"], lra=11)
