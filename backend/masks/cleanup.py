"""Steadying and cleaning up a clip: ``clip.stab``.

{on, strength 0..100, zoom 0 (as much as needed) or 1..2, fps, t0, path, denoise, deflicker, sharpen (each 0..100)}
``path`` is the camera's movement in the source, one step per frame from ``t0``: base64 of little-endian int16 triples
(dx, dy in 1/32768 of the picture's width and height, turn in 1/20000 radian). How strongly it is smoothed is
decided when drawing, so ``strength`` can be moved without looking at the video again. ui/masks.js does the same."""
from __future__ import annotations

import array
import base64
import functools
import math
import sys

from ..render import hooks
from . import track

SHARE, TURN = 32768., 20000.
MAX_ZOOM = 1.35
SIDE = 480
CLEANERS = ("denoise", "deflicker", "sharpen")


def checked(value):
    if set(value) - {"on", "strength", "zoom", "fps", "t0", "path", *CLEANERS}:
        raise ValueError("stab takes on, strength, zoom, fps, t0, path, denoise, deflicker and sharpen.")
    out = {}
    if not isinstance(value.get("on", True), bool):
        raise ValueError("stab on is true or false.")
    if value.get("on") is False:
        out["on"] = False
    for name in CLEANERS:
        if value.get(name):
            out[name] = track._num(name, value[name], 0, 100)
    if value.get("path"):
        try:
            steps(value["path"])
        except Exception:
            raise ValueError("The measured movement is not readable. Measure it again.") from None
        out.update(path=value["path"], fps=track._num("fps", value.get("fps", 30), 1, 240), t0=track._num("t0", value.get("t0", 0), 0, 1e7),
                   strength=track._num("strength", value.get("strength", 50), 0, 100))
        if value.get("zoom"):
            out["zoom"] = track._num("zoom", value["zoom"], 1, 2)
    return out if set(out) - {"on"} else {}


def pack(rows):
    """[(dx, dy, turn)] per frame -> text; what rounding drops is carried on, so the sum stays right."""
    left, out = [0., 0., 0.], array.array("h")
    for row in rows:
        for n, unit in enumerate((SHARE, SHARE, TURN)):
            want = row[n] * unit + left[n]
            put = max(-32767, min(32767, round(want)))
            left[n] = want - put
            out.append(put)
    if sys.byteorder == "big":
        out.byteswap()
    return base64.b64encode(out.tobytes()).decode("ascii")


def steps(text):
    raw = array.array("h")
    raw.frombytes(base64.b64decode(text, validate=True))
    if sys.byteorder == "big":
        raw.byteswap()
    if not raw or len(raw) % 3:
        raise ValueError("Incomplete movement.")
    return raw


@functools.lru_cache(maxsize=16)
def corrections(text, fps, strength, zoom, ratio):
    """(zoom, [(dx, dy, turn)]) that hold the picture still. ratio: width / height."""
    raw, sums, at = steps(text), ([], [], []), [0., 0., 0.]
    for n in range(0, len(raw), 3):
        for k, unit in enumerate((SHARE, SHARE, TURN)):
            at[k] += raw[n + k] / unit
            sums[k].append(at[k])
    # Three passes of a moving average: close to a bell curve, and quick for an hour of video.
    half = int(round(strength / 100 * 1.2 * fps))
    want = []
    for row in sums:
        smooth = row
        for _ in range(3 if half else 0):
            smooth = average(smooth, half)
        want.append([a - b for a, b in zip(smooth, row)])
    if not zoom:
        need = 0.
        for dx, dy, turn in zip(*want):
            need = max(need, abs(dx) + abs(turn) / 2 / ratio, abs(dy) + abs(turn) / 2 * ratio)
        zoom = min(MAX_ZOOM, 1 / max(.01, 1 - 2 * need)) if need else 1.
    room, rows = (1 - 1 / zoom) / 2, []
    for dx, dy, turn in zip(*want):
        most = room / max(1e-9, max(1 / ratio, ratio) / 2)
        turn = max(-most, min(most, turn))
        rx, ry = max(0., room - abs(turn) / 2 / ratio), max(0., room - abs(turn) / 2 * ratio)
        rows.append((max(-rx, min(rx, dx)), max(-ry, min(ry, dy)), turn))
    return zoom, rows


def average(row, half):
    """Moving average over ``half`` values on each side; the ends count themselves again."""
    size, padded = 2 * half + 1, [row[0]] * half + list(row) + [row[-1]] * half
    total, out = sum(padded[:size]), []
    for n in range(len(row)):
        out.append(total / size)
        if n + size < len(padded):
            total += padded[n + size] - padded[n]
    return out


def steady(clip, media, t):
    """(dx, dy, turn, zoom) at source second t, or None when the clip is not steadied."""
    s = clip.get("stab") or {}
    if not s.get("path") or s.get("on") is False or not s.get("strength", 50):
        return None
    ratio = float(media.get("w") or 16) / float(media.get("h") or 9)
    zoom, rows = corrections(s["path"], s["fps"], s.get("strength", 50), s.get("zoom", 0), ratio)
    at = max(0., min(len(rows) - 1., (t - s["t0"]) * s["fps"]))
    n = min(len(rows) - 1, int(at))
    a, b, k = rows[n], rows[min(len(rows) - 1, n + 1)], at - n
    return (*(p + (q - p) * k for p, q in zip(a, b)), zoom)


def steady_point(clip, media, t, u, v):
    """Where a place of the picture lies after steadying, in shares."""
    s = steady(clip, media, t)
    if not s:
        return u, v
    dx, dy, turn, zoom = s
    ratio = float(media.get("w") or 16) / float(media.get("h") or 9)
    x, y = (u - .5) * ratio, v - .5
    c, d = math.cos(turn), math.sin(turn)
    return .5 + ((x * c - y * d) / ratio + dx) * zoom, .5 + (x * d + y * c + dy) * zoom


def hold(clip, ctx):
    """Export stage "source": turned and moved against the camera, enlarged to hide the edges."""
    if not steady(clip, ctx.media, float(clip["in"])):
        return []
    span = 0. if ctx.held else max(0., min(ctx.length - ctx.local, float(ctx.extent)))
    count, fps = math.ceil(span * float(ctx.fps)) + 2, float(ctx.fps)
    rows = [(n / fps, *steady(clip, ctx.media, hooks.source_at(clip, min(ctx.length, ctx.local + n / fps)))) for n in range(1 if ctx.held else count)]
    zoom = rows[0][4]
    turn = track.curve(track.thin([(r[0], r[3]) for r in rows], .00005), "t")
    x, y = (track.curve(track.thin([(r[0], r[n]) for r in rows], .0001), "t") for n in (1, 2))
    # Twice the size while it moves: whole pixels there are half pixels of the source.
    return ["format=rgba", "rotate=a='%s':c=black@0" % turn, "scale=iw*2:ih*2:flags=bilinear",
            "crop=w='iw/%.6f':h='ih/%.6f':x='(iw-ow)/2-(%s)*iw':y='(ih-oh)/2-(%s)*ih':exact=1" % (zoom, zoom, x, y)]


def clean(clip, ctx):
    """Export stage "source": noise, flicker and sharpness, before anything else touches the pixels."""
    s = clip.get("stab") or {}
    if s.get("on") is False:
        return []
    filters, amount = [], s.get("denoise", 0) / 100
    moving = ctx.media.get("kind") == "video" and not ctx.held
    if amount:
        if moving:
            a, b = .01 + .07 * amount, .02 + .14 * amount
            filters.append("atadenoise=" + ":".join("%da=%.4f:%db=%.4f" % (n, a, n, b) for n in range(3)) + ":s=9")
        filters.append("gblur=sigma=%.3f" % (.2 + .6 * amount))
    if s.get("deflicker") and moving:
        filters.append("deflicker=size=%d:mode=am" % max(3, round(3 + s["deflicker"] / 100 * 26)))
    if s.get("sharpen"):
        filters.append("unsharp=lx=5:ly=5:la=%.3f:cx=5:cy=5:ca=0" % (s["sharpen"] / 100 * 2))
    if not filters:
        return []
    codec = str(ctx.media.get("video_codec") or ctx.media.get("codec") or "").lower()
    if moving and codec not in ("vp8", "vp9"):
        return filters

    def wire(graph, src, dst):
        # These filters drop transparency: it is kept aside and put back.
        a, b, c, d = (ctx.label() for _ in range(4))
        graph.append("[%s]format=rgba,split[%s][%s]" % (src, a, b))
        graph.append("[%s]alphaextract[%s]" % (a, c))
        graph.append("[%s]%s,format=rgba[%s]" % (b, ",".join(filters), d))
        graph.append("[%s][%s]alphamerge[%s]" % (d, c, dst))
    return [wire]


# ---------- measuring the camera ----------
def between(before, now, stride, width, height, pad, spots, patches):
    """(dx, dy, turn) in pixels and radians from one grey frame to the next, from many small patches."""
    patch, flat = patches
    found = []
    for (x, y), (gx, gy) in spots:
        known = flat(patch.take(before, x, y))
        if known[1] < 60:      # no texture: nothing to hold on to
            continue
        cache = {}

        def score(px, py):
            if (px, py) not in cache:
                cache[px, py] = patch.match(now, px, py, known) if abs(px - x) <= pad - 2 and abs(py - y) <= pad - 2 else -1.
            return cache[px, py]
        best = max((score(x + i, y + j), x + i, y + j) for j in range(-12, 13, 4) for i in range(-12, 13, 4))
        top, px, py = max(best, (score(x + gx, y + gy), x + gx, y + gy))
        hop = 2
        while hop:
            near = max((score(px + i * hop, py + j * hop), px + i * hop, py + j * hop) for i in (-1, 0, 1) for j in (-1, 0, 1))
            if near[0] > top:
                top, px, py = near
            else:
                hop //= 2
        if top > .7:
            found.append((x - pad - width / 2, y - pad - height / 2,
                          px - x + track.peak(score(px - 1, py), top, score(px + 1, py)), py - y + track.peak(score(px, py - 1), top, score(px, py + 1))))
    if len(found) < 3:
        return None
    # What most patches agree on is the camera; a moving player is left out.
    middle = len(found) // 2
    mx, my = sorted(f[2] for f in found)[middle], sorted(f[3] for f in found)[middle]
    kept = sorted(found, key=lambda f: abs(f[2] - mx) + abs(f[3] - my))[:max(3, len(found) * 2 // 3)]
    turn = 0.
    for _ in range(2):
        cx, cy, dx, dy = (sum(f[n] for f in kept) / len(kept) for n in range(4))
        spread = sum((f[0] - cx) ** 2 + (f[1] - cy) ** 2 for f in kept)
        turn = sum((f[0] - cx) * (f[3] - dy) - (f[1] - cy) * (f[2] - dx) for f in kept) / spread if spread > 100 else 0.
        # The movement at the middle of the picture, without the part that the turn adds at a patch.
        sx, sy = dx + turn * cy, dy - turn * cx
        kept = [f for f in found if abs(f[2] - (sx - turn * f[1])) + abs(f[3] - (sy + turn * f[0])) < 1.5] or kept
        if len(kept) < 3:
            break
    return sx, sy, turn


def measure(ffmpeg, path, media, lo, hi, check=None, progress=None):
    """The camera's movement over source seconds lo..hi: {fps, t0, path}."""
    width, height = track.size_for(media, SIDE)
    rate, lo = min(track.RATE, track.rate_of(media)), track.on_frame(media, lo)
    pad, stride = 24, width + 48
    patch = track.Patch(stride, 13, 13, cells=14)
    spots = [[(round(pad + width * (i + .5) / 5), round(pad + height * (j + .5) / 4)), (0, 0)] for j in range(4) for i in range(5)]
    rows, before, last, total = [], None, (0., 0., 0.), max(1, (hi - lo) * rate)
    for _, raw in track.frames(ffmpeg, path, lo, hi - lo + 1 / rate, width, height, rate, pad, check):
        if before is not None:
            guess = (round(last[0]), round(last[1]))
            got = between(before, raw, stride, width, height, pad, [(s[0], guess) for s in spots], (patch, patch.flat))
            last = got or (0., 0., 0.)
        rows.append((last[0] / width, last[1] / height, last[2]) if before is not None else (0., 0., 0.))
        before = raw
        if progress and len(rows) % 10 == 0:
            progress(min(1., len(rows) / total))
    if len(rows) < 3:
        raise ValueError("There is no moving picture to measure.")
    return dict(fps=round(rate, 5), t0=round(lo, 5), path=pack(rows))

