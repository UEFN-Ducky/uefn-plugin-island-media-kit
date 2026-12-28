"""Masks on a picture or video clip: ``clip.masks``, a list drawn in order.

One mask: {id, shape: rect|ellipse|polygon|pen, mode: add|subtract|intersect, use: cut|blur|pixelate|dim,
x, y, w, h, rot, round, feather, grow, invert, opacity, amount, points, keys, follow, privacy, on, name}.
x, y (centre), w and h are shares of the picture (0..1), so a mask stays on the content when the clip moves,
scales or turns. rot is degrees; round 0..1; feather and grow are percent of the picture's shorter side; amount is
percent (blur, pixelate, dim). ``points`` lie in the mask's box, 0..1: {x, y} for polygon, and handles
{ix, iy, ox, oy} beside the point for pen. ``keys`` are [{t, ease, any of the numbers, points}] with t in SOURCE
seconds: trimming, splitting and speed changes leave the shape on its content.
``follow`` {item, ref, size} moves it with an item of clip.tracked (track.py). ``privacy`` marks a blur that must
never miss: an export stops while its target is lost.

Masks with the same ``use`` form one shape. ui/masks.js draws the same outlines from the same numbers."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path

from ..edit.anim import EASES, ease
from ..render import hooks
from . import track

SHAPES, MODES, USES = ("rect", "ellipse", "polygon", "pen"), ("add", "subtract", "intersect"), ("cut", "blur", "pixelate", "dim")
# name: (default, lowest, highest)
NUMBERS = dict(x=(.5, -5, 6), y=(.5, -5, 6), w=(.5, .001, 10), h=(.5, .001, 10), rot=(0, -3600, 3600), round=(0, 0, 1),
               feather=(0, 0, 50), grow=(0, -50, 50), opacity=(1, 0, 1), amount=(50, 0, 100))
ANIMATED = ("x", "y", "w", "h", "rot", "round", "feather", "grow", "opacity")
MAX_MASKS, MAX_KEYS, MAX_POINTS = 24, 400, 200
STILL_SIDE, MOVING_SIDE = 1920, 960   # longest side of a drawn mask; it is scaled to the picture
FOLDER = [None]                       # build() sets it: where drawn masks are kept
_LOCK = threading.Lock()


def number(name, value, lo, hi):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name + " must be a number")
    if not lo <= value <= hi:
        raise ValueError("%s goes from %s to %s" % (name, lo, hi))
    return round(float(value), 6)


def _points(rows, shape, count=None):
    if not isinstance(rows, list) or not 3 <= len(rows) <= MAX_POINTS or (count and len(rows) != count):
        raise ValueError("Every key needs the same number of points." if count else "A %s needs 3 to %d points." % (shape, MAX_POINTS))
    names, out = ("x", "y", "ix", "iy", "ox", "oy") if shape == "pen" else ("x", "y"), []
    for row in rows:
        if isinstance(row, (list, tuple)):
            row = dict(zip(names, row))
        if not isinstance(row, dict) or "x" not in row or "y" not in row or set(row) - set(names):
            raise ValueError("Points take " + ", ".join(names) + ".")
        out.append({k: number("Point " + k, row[k], -10, 10) for k in names if k in ("x", "y") or row.get(k)})
    return out


def checked(rows):
    """The masks with every value checked; inside a mask a value at its default is not kept."""
    if not isinstance(rows, list) or len(rows) > MAX_MASKS:
        raise ValueError("A clip holds up to %d masks." % MAX_MASKS)
    out, seen = [], set()
    allowed = set(NUMBERS) | {"id", "name", "shape", "mode", "use", "on", "invert", "points", "keys", "follow", "privacy"}
    for row in rows:
        if not isinstance(row, dict) or set(row) - allowed:
            raise ValueError("A mask takes " + ", ".join(sorted(allowed)) + ".")
        shape, mode, use = row.get("shape", "rect"), row.get("mode", "add"), row.get("use", "cut")
        for value, known, name in ((shape, SHAPES, "shape"), (mode, MODES, "mode"), (use, USES, "use")):
            if value not in known:
                raise ValueError("Mask %s is one of %s." % (name, ", ".join(known)))
        ident = str(row.get("id") or uuid.uuid4().hex[:8])[:40]
        if ident in seen:
            raise ValueError("Two masks have the same id.")
        seen.add(ident)
        m = dict(id=ident, shape=shape)
        if mode != "add":
            m["mode"] = mode
        if use != "cut":
            m["use"] = use
        if row.get("name"):
            m["name"] = str(row["name"])[:60]
        for flag, default in (("on", True), ("invert", False), ("privacy", False)):
            value = row.get(flag, default)
            if not isinstance(value, bool):
                raise ValueError("Mask %s is true or false." % flag)
            if value != default:
                m[flag] = value
        drawn = shape in ("polygon", "pen")
        for name, (default, lo, hi) in NUMBERS.items():
            if drawn and name in ("w", "h"):
                default = 1
            value = number("Mask " + name, row.get(name, default), lo, hi)
            if value != default:
                m[name] = value
        if drawn:
            m["points"] = _points(row.get("points"), shape)
        keys = row.get("keys") or []
        if not isinstance(keys, list) or len(keys) > MAX_KEYS:
            raise ValueError("A mask holds up to %d keys." % MAX_KEYS)
        kept = {}
        for key in keys:
            if not isinstance(key, dict) or set(key) - set(ANIMATED) - {"t", "ease", "points"}:
                raise ValueError("Mask keys take t, ease, points, " + ", ".join(ANIMATED) + ".")
            k = dict(t=number("Mask key t", key.get("t"), 0, 1e7))
            if key.get("ease", "linear") not in EASES:
                raise ValueError("Mask ease is one of " + ", ".join(EASES) + ".")
            if key.get("ease", "linear") != "linear":
                k["ease"] = key["ease"]
            for name in ANIMATED:
                if key.get(name) is not None:
                    k[name] = number("Mask " + name, key[name], *NUMBERS[name][1:])
            if key.get("points") is not None:
                if not drawn:
                    raise ValueError("Only polygon and pen masks have points.")
                k["points"] = _points(key["points"], shape, len(m["points"]))
            if len(k) > 1 + ("ease" in k):
                kept[k["t"]] = k
        if kept:
            m["keys"] = [kept[t] for t in sorted(kept)]
        if row.get("follow"):
            f = row["follow"]
            if not isinstance(f, dict) or not f.get("item") or set(f) - {"item", "ref", "size"}:
                raise ValueError("follow takes item, ref (source seconds) and size.")
            m["follow"] = dict(item=str(f["item"])[:40], ref=number("follow ref", f.get("ref", 0), 0, 1e7))
            if f.get("size") is False:
                m["follow"]["size"] = False
        out.append(m)
    return out


def _between(keys, name, t):
    """(earlier value, later value, 0..1) of one animated value at source second t, or None."""
    rows = [k for k in keys if name in k]
    if not rows:
        return None
    if t <= rows[0]["t"]:
        return rows[0][name], rows[0][name], 0.
    for a, b in zip(rows, rows[1:]):
        if t < b["t"]:
            return a[name], b[name], ease(b.get("ease", "linear"), (t - a["t"]) / (b["t"] - a["t"]))
    return rows[-1][name], rows[-1][name], 0.


def state(mask, t, clip=None):
    """The mask at source second t: every number, the points, moved with what it follows."""
    drawn = mask["shape"] in ("polygon", "pen")
    s = {k: mask.get(k, 1 if drawn and k in ("w", "h") else d) for k, (d, _, _) in NUMBERS.items()}
    s["points"] = mask.get("points")
    keys = mask.get("keys") or []
    for name in ANIMATED:
        found = _between(keys, name, t)
        if found:
            s[name] = found[0] + (found[1] - found[0]) * found[2]
    found = _between(keys, "points", t)
    if found:
        a, b, k = found
        s["points"] = [{n: p.get(n, 0) + (q.get(n, 0) - p.get(n, 0)) * k for n in set(p) | set(q)} for p, q in zip(a, b)]
    follow = mask.get("follow")
    item = track.item(clip, follow["item"]) if follow and clip else None
    if item:
        now, ref = track.position(item, t), track.position(item, follow["ref"])
        kw = kh = 1.
        if follow.get("size", True) and item["kind"] == "area":
            kw, kh = now["w"] / max(1e-6, ref["w"]), now["h"] / max(1e-6, ref["h"])
        s["x"], s["y"] = now["x"] + (s["x"] - ref["x"]) * kw, now["y"] + (s["y"] - ref["y"]) * kh
        s["w"], s["h"] = s["w"] * kw, s["h"] * kh
    return s


def outline(mask, s, W, H):
    """The mask's closed outline in pixels of a W x H picture. ui/masks.js has the same function."""
    bw, bh, pts = s["w"] * W, s["h"] * H, []
    if mask["shape"] == "rect":
        r = s["round"] * min(bw, bh) / 2
        if r < .01:
            pts = [(-bw / 2, -bh / 2), (bw / 2, -bh / 2), (bw / 2, bh / 2), (-bw / 2, bh / 2)]
        else:
            for n, (cx, cy) in enumerate(((bw / 2 - r, -bh / 2 + r), (bw / 2 - r, bh / 2 - r), (-bw / 2 + r, bh / 2 - r), (-bw / 2 + r, -bh / 2 + r))):
                for i in range(17):
                    a = (n - 1 + i / 16) * math.pi / 2
                    pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    elif mask["shape"] == "ellipse":
        pts = [(math.cos(i * math.pi / 64) * bw / 2, math.sin(i * math.pi / 64) * bh / 2) for i in range(128)]
    else:
        rows = s["points"]
        if mask["shape"] == "polygon":
            pts = [((p["x"] - .5) * bw, (p["y"] - .5) * bh) for p in rows]
        else:
            for p, q in zip(rows, rows[1:] + rows[:1]):
                a, d = (p["x"], p["y"]), (q["x"], q["y"])
                b, c = (a[0] + p.get("ox", 0), a[1] + p.get("oy", 0)), (d[0] + q.get("ix", 0), d[1] + q.get("iy", 0))
                steps = 1 if a == b and c == d else 24
                for i in range(steps):
                    k = i / steps
                    u = 1 - k
                    x, y = (u ** 3 * a[n] + 3 * u * u * k * b[n] + 3 * u * k * k * c[n] + k ** 3 * d[n] for n in (0, 1))
                    pts.append(((x - .5) * bw, (y - .5) * bh))
    turn = s["rot"] * math.pi / 180
    cos, sin = math.cos(turn), math.sin(turn)
    return [(s["x"] * W + x * cos - y * sin, s["y"] * H + x * sin + y * cos) for x, y in pts]


def draw(rows, t, W, H, clip=None, fine=3):
    """The masks of one use at source second t as a grey picture: white is inside."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    short, whole = min(W, H), None
    for mask in rows:
        s = state(mask, t, clip)
        sigma, grow = s["feather"] / 200 * short, s["grow"] / 100 * short
        pad = int(math.ceil(3 * sigma)) + 2
        shape = Image.new("L", ((W + 2 * pad) * fine, (H + 2 * pad) * fine), 0)
        pen = ImageDraw.Draw(shape)
        pts = [((x + pad) * fine - .5, (y + pad) * fine - .5) for x, y in outline(mask, s, W, H)]
        pen.polygon(pts, fill=255)
        if abs(grow) > .01:
            ink, r = 255 if grow > 0 else 0, abs(grow) * fine
            pen.line(pts + pts[:1], fill=ink, width=max(1, round(2 * r)))
            for x, y in pts:
                pen.ellipse((x - r, y - r, x + r, y + r), fill=ink)
        shape = shape.reduce(fine)
        if sigma > .05:
            shape = shape.filter(ImageFilter.GaussianBlur(sigma))
        shape = shape.crop((pad, pad, pad + W, pad + H))
        if mask.get("invert"):
            shape = ImageChops.invert(shape)
        if s["opacity"] < 1:
            shape = shape.point([round(v * s["opacity"]) for v in range(256)])
        mode = mask.get("mode", "add")
        if whole is None:
            whole = Image.new("L", (W, H), 0 if mode == "add" else 255)
        whole = (ImageChops.screen(whole, shape) if mode == "add" else
                 ImageChops.multiply(whole, shape if mode == "intersect" else ImageChops.invert(shape)))
    return whole


def active(clip, use=None):
    return [m for m in clip.get("masks") or [] if m.get("on", True) and (use is None or m.get("use", "cut") == use)]


def moves(rows):
    return any(len(m.get("keys") or []) > 1 or m.get("follow") for m in rows)


def _folder():
    made = FOLDER[0]() if FOLDER[0] else Path(tempfile.gettempdir()) / "imk-masks"
    made.mkdir(parents=True, exist_ok=True)
    return made


def _tidy(folder, keep):
    """Drawn masks nobody used for a day go."""
    for old in folder.iterdir():
        try:
            if old != keep and time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass


def files(rows, clip, W, H, times):
    """PNG files of the masks at these source seconds, drawn once per content. Returns the folder."""
    items = {m["follow"]["item"]: track.item(clip, m["follow"]["item"]) for m in rows if m.get("follow")}
    key = hashlib.sha256(json.dumps([1, rows, items, W, H, [round(t, 5) for t in times]], sort_keys=True).encode()).hexdigest()[:32]
    folder = _folder()
    target = folder / key
    with _LOCK:
        if (target / "done").is_file():
            (target / "done").touch()
            return target
        work = folder / (key + "." + uuid.uuid4().hex[:6])
        work.mkdir()
        last = None
        for n, t in enumerate(times):
            now = [state(m, t, clip) for m in rows]
            if now != last:
                last = now
                draw(rows, t, W, H, clip, fine=3 if len(times) == 1 else 2).save(work / "last.png", compress_level=1)
                raw = (work / "last.png").read_bytes()
            (work / ("%06d.png" % n)).write_bytes(raw)
        (work / "last.png").unlink()
        (work / "done").touch()
        shutil.rmtree(target, ignore_errors=True)
        work.replace(target)
        _tidy(folder, target)
    return target


def size_of(media, side):
    """Size to draw a mask at: the picture's shape, its longest side at most ``side``."""
    w, h = max(1, int(media.get("w") or 1280)), max(1, int(media.get("h") or 720))
    k = min(1., side / max(w, h))
    return max(2, round(w * k)), max(2, round(h * k))


def stream(rows, clip, ctx):
    """Input label of the masks as a video running beside the clip's own frames."""
    still = ctx.held or not moves(rows)
    W, H = size_of(ctx.media, STILL_SIDE if still else MOVING_SIDE)
    if still:
        return ctx.input(files(rows, clip, W, H, [hooks.source_at(clip, ctx.local)]) / "000000.png")
    count = math.ceil(max(0., min(ctx.length - ctx.local, float(ctx.extent))) * float(ctx.fps)) + 2
    times = [hooks.source_at(clip, min(ctx.length, ctx.local + n / float(ctx.fps))) for n in range(count)]
    folder = files(rows, clip, W, H, times)
    return ctx.input(folder / "%06d.png", "-framerate", str(ctx.fps), "-start_number", "0")


def masked(graph, picture, reference, mask, dst, label):
    """picture with its transparency taken from ``mask``, limited to where ``reference`` is not transparent."""
    size, seen, scaled, alpha = label(), label(), label(), label()
    graph.append("[%s]split[%s][%s]" % (reference, size, seen))
    graph.append("%s[%s]scale=w=rw:h=rh:flags=bilinear,format=gray[%s]" % (mask, size, scaled))
    graph.append("[%s]format=rgba,alphaextract,format=gray[%sx];[%sx][%s]blend=all_mode=multiply[%s]" % (seen, alpha, alpha, scaled, alpha))
    graph.append("[%s]format=rgba[%sp];[%sp][%s]alphamerge[%s]" % (picture, alpha, alpha, alpha, dst))


def _treatment(use, amount, W, H):
    """What happens inside a mask that does not cut; sizes follow the picture as in ui/masks.js."""
    short = min(W, H)
    if use == "blur":
        return "gblur=sigma=%.4f:steps=2" % max(.1, amount / 100 * .08 * short)
    if use == "pixelate":
        block = max(2, round(amount / 100 * .16 * short))
        return "pixelize=w=%d:h=%d:mode=avg" % (block, block)
    return "lutrgb=r=val*{0}:g=val*{0}:b=val*{0}".format(format(1 - amount / 100, ".4f"))


def layer(clip, ctx):
    """Export stage "source": blurred, pixelated and dimmed areas, on the picture's own pixels."""
    steps = []
    W, H = int(ctx.media["w"]), int(ctx.media["h"])
    for use in USES[1:]:
        rows = active(clip, use)
        if not rows:
            continue
        # Raised here, so an export with a lost privacy blur stops before it starts.
        track.guard(clip, rows, ctx)
        filt = _treatment(use, rows[0].get("amount", 50), W, H)

        def wire(graph, src, dst, rows=rows, filt=filt):
            base, seen, work, done, over = (ctx.label() for _ in range(5))
            graph.append("[%s]format=rgba,split=3[%s][%s][%s]" % (src, base, seen, work))
            graph.append("[%s]%s[%s]" % (work, filt, done))
            masked(graph, done, seen, stream(rows, clip, ctx), over, ctx.label)
            graph.append("[%s][%s]overlay=format=auto[%s]" % (base, over, dst))
        steps.append(wire)
    return steps


def cut(clip, ctx):
    """Export stage "source": the shape that is left of the picture."""
    rows = active(clip, "cut")
    if not rows:
        return []
    track.guard(clip, rows, ctx)

    def wire(graph, src, dst):
        picture, seen = ctx.label(), ctx.label()
        graph.append("[%s]split[%s][%s]" % (src, picture, seen))
        masked(graph, picture, seen, stream(rows, clip, ctx), dst, ctx.label)
    return [wire]
