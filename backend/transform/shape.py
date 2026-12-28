"""What crop, corner pin, width and height, skew and anchor do to a clip's picture. ui/gizmo.js (IMKShape) has the
same math for the preview.

A point of the picture is (u, v), 0 to 1 from its top left. In order: the crop hides edges, the corners pull the
picture into a four-sided shape, width and height stretch it, the skew slants it, and the anchor becomes the
point that position, rotation and scale work on."""
from __future__ import annotations

import math

CORNERS = ((0, 0), (1, 0), (1, 1), (0, 1))  # top left, top right, bottom right, bottom left
MAX_AXIS = 6144  # a stretched picture is prepared at no more pixels than this along one side


def crop_of(clip):
    c = clip.get("crop") or {}
    return tuple(float(c.get(k) or 0) for k in "ltrb")


def pins(clip):
    moved = clip.get("corners")
    return [(u + (float(moved[i][0]) if moved else 0), v + (float(moved[i][1]) if moved else 0)) for i, (u, v) in enumerate(CORNERS)]


def convex(points):
    """All four corners turn the same way, with some area left."""
    turns = []
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = points[i], points[(i + 1) % 4], points[(i + 2) % 4]
        turns.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
    return min(turns) > 1e-3


def multiply(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def inverse(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-9:
        return None
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]


def at(m, x, y):
    w = m[2][0] * x + m[2][1] * y + m[2][2]
    w = w if abs(w) > 1e-9 else 1e-9
    return (m[0][0] * x + m[0][1] * y + m[0][2]) / w, (m[1][0] * x + m[1][1] * y + m[1][2]) / w


def pinned(clip):
    """(u, v) -> (u, v) with the corners pulled to where they are."""
    if not clip.get("corners"):
        return [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pins(clip)
    dx1, dx2, sx, dy1, dy2, sy = x1 - x2, x3 - x2, x0 - x1 + x2 - x3, y1 - y2, y3 - y2, y0 - y1 + y2 - y3
    den = dx1 * dy2 - dx2 * dy1
    g, h = (sx * dy2 - dx2 * sy) / den, (dx1 * sy - sx * dy1) / den
    return [[x1 - x0 + g * x1, x3 - x0 + h * x3, x0], [y1 - y0 + g * y1, y3 - y0 + h * y3, y0], [g, h, 1]]


def slant(clip):
    """Width, height and skew: a 2x2 matrix."""
    value = lambda k, d: float(clip[k]) if clip.get(k) is not None else d
    sx, sy = value("sx", 1), value("sy", 1)
    tx, ty = (math.tan(math.radians(value(k, 0))) for k in ("skx", "sky"))
    return (sx, tx * sy), (ty * sx, sy)


def anchor(clip):
    return tuple(float(clip[k]) if clip.get(k) is not None else .5 for k in ("ax", "ay"))


def matrix(clip, w, h):
    """(u, v) -> pixels from the anchor, for a picture that is w x h pixels before all this."""
    (a, b), (c, d) = slant(clip)
    ax, ay = anchor(clip)
    return multiply([[a * w, b * h, -a * ax * w - b * ay * h], [c * w, d * h, -c * ax * w - d * ay * h], [0, 0, 1]], pinned(clip))


def outline(clip, w, h):
    """The four corners of what is left after the crop, in pixels from the anchor."""
    left, top, right, bottom = crop_of(clip)
    m = matrix(clip, w, h)
    return [at(m, u, v) for u, v in ((left, top), (1 - right, top), (1 - right, 1 - bottom), (left, 1 - bottom))]


def placed(clip, fit_w, fit_h, W, H):
    """The outline on a W x H frame, for a picture that is fit_w x fit_h there at 100 %."""
    s, flip, rot = float(clip.get("scale") or 1), -1 if clip.get("flip") else 1, math.radians(float(clip.get("rot") or 0))
    x0, y0 = W / 2 + float(clip.get("x") or 0) / 100 * W, H / 2 + float(clip.get("y") or 0) / 100 * H
    out = []
    for x, y in outline(clip, fit_w, fit_h):
        x, y = x * s * flip, y * s
        out.append((x0 + x * math.cos(rot) - y * math.sin(rot), y0 + x * math.sin(rot) + y * math.cos(rot)))
    return out


def anchor_moved(clip, ax, ay, fit_w, fit_h, W, H):
    """x and y (percent of the frame) that keep the picture where it is when the anchor goes to ax, ay."""
    s, flip, rot = float(clip.get("scale") or 1), -1 if clip.get("flip") else 1, math.radians(float(clip.get("rot") or 0))
    (a, b), (c, d) = slant(clip)
    was = anchor(clip)
    u, v = (ax - was[0]) * fit_w, (ay - was[1]) * fit_h
    x, y = (a * u + b * v) * s * flip, (c * u + d * v) * s
    return (float(clip.get("x") or 0) + (x * math.cos(rot) - y * math.sin(rot)) / W * 100,
            float(clip.get("y") or 0) + (x * math.sin(rot) + y * math.cos(rot)) / H * 100)


def bent(clip):
    """True for skew and moved corners; anything else keeps its edges level."""
    (_, b), (c, _) = slant(clip)
    return bool(clip.get("corners") or b or c)


def canvas(clip, sw, sh):
    """How the changed picture is prepared for the export: (pixels wide, high, how many times wider and higher
    than the picture the area is that they cover). The anchor is in the middle, so it stays put while the clip
    turns or grows, and nothing that reaches past the old edges is lost."""
    if not shaped(clip):
        return sw, sh, 1., 1.
    reach = outline(clip, sw, sh)

    def side(size, far, *stretch):
        area = max(size, 2 * far)
        # As many pixels as were filmed: a picture pulled wider holds no more detail than before.
        density = min(1 / max(1, *map(abs, stretch)), MAX_AXIS / area)
        pixels = 2 * math.ceil(area * density / 2) + 4  # with a clear border, so the edges stay sharp
        return pixels, pixels / density / size
    (a, b), (c, d) = slant(clip)
    cw, gx = side(sw, max(abs(p[0]) for p in reach), a, b)
    ch, gy = side(sh, max(abs(p[1]) for p in reach), c, d)
    return cw, ch, gx, gy


def filters(clip, sw, sh, ctx):
    """ffmpeg steps that turn the sw x sh picture into canvas()."""
    out = ["format=rgba"]
    left, top, right, bottom = crop_of(clip)
    if any((left, top, right, bottom)):
        x, y = min(sw - 1, round(left * sw)), min(sh - 1, round(top * sh))
        w, h = max(1, round((1 - right) * sw) - x), max(1, round((1 - bottom) * sh) - y)
        out += ["crop=%d:%d:%d:%d:exact=1" % (w, h, x, y), "pad=%d:%d:%d:%d:color=black@0" % (sw, sh, x, y)]
    if not shaped(clip):
        return out
    cw, ch, gx, gy = canvas(clip, sw, sh)
    dx, dy = cw / (gx * sw), ch / (gy * sh)  # canvas pixels for one pixel of the frame the picture was measured in
    if not bent(clip):
        (a, _), (_, d) = slant(clip)
        ax, ay = anchor(clip)
        w, h = max(1, round(sw * a * dx)), max(1, round(sh * d * dy))
        return out + ["scale=%d:%d:flags=bilinear" % (w, h),
                      "pad=%d:%d:%d:%d:color=black@0" % (cw, ch, max(0, round(cw / 2 - ax * w)), max(0, round(ch / 2 - ay * h)))]
    # The app's ffmpeg has no perspective filter. remap takes whole pixels, so it works at twice the size and
    # the result is scaled down; where each pixel comes from is worked out for one frame and repeated.
    fine = 2 if cw * ch <= 9_000_000 else 1
    border = 2
    into = [[1 / (sw * fine), 0, (.5 - border) / (sw * fine)], [0, 1 / (sh * fine), (.5 - border) / (sh * fine)], [0, 0, 1]]
    onto = [[dx * fine, 0, cw * fine / 2 - .5], [0, dy * fine, ch * fine / 2 - .5], [0, 0, 1]]
    back = inverse(multiply(multiply(onto, matrix(clip, sw, sh)), into))
    if back is None:  # slanted into a line: nothing to see
        return out + ["scale=%d:%d" % (cw, ch), "lutrgb=a=0"]
    num = ctx.num
    row = lambda r: "(" + num(r[0]) + "*X+" + num(r[1]) + "*Y+" + num(r[2]) + ")"

    def wire(steps, src, dst):
        big, across, down = ctx.label(), ctx.label(), ctx.label()
        pw, ph = sw * fine + 2 * border, sh * fine + 2 * border
        steps.append("[%s]scale=%d:%d:flags=bilinear,pad=%d:%d:%d:%d:color=black@0[%s]" % (src, sw * fine, sh * fine, pw, ph, border, border, big))
        for name, first, second, most, other in ((across, back[0], back[1], pw, ph), (down, back[1], back[0], ph, pw)):
            # A spot outside the picture takes the clear pixel in the corner.
            value = ("st(0,%s);st(1,%s/ld(0));st(2,%s/ld(0));between(ld(1),0,%d)*between(ld(2),0,%d)*round(ld(1))"
                     % (row(back[2]), row(first), row(second), most - 1, other - 1))
            steps.append("color=c=black:s=%dx%d:r=%s:d=%s,trim=end_frame=1,format=gray16le,geq=lum='%s',loop=loop=-1:size=1:start=0,setpts=N/(%s*TB)[%s]"
                         % (cw * fine, ch * fine, ctx.fps, num(1 / float(ctx.fps)), value, ctx.fps, name))
        steps.append("[%s][%s][%s]remap,scale=%d:%d:flags=area[%s]" % (big, across, down, cw, ch, dst))
    return out + [wire]


def shaped(clip):
    """True when more than the crop is changed."""
    return bool(clip.get("corners")) or slant(clip) != ((1, 0), (0, 1)) or anchor(clip) != (.5, .5)


def changed(clip):
    """True for a picture or video with any of this; a title is drawn at its own size and never cropped."""
    return clip.get("kind") != "text" and not str(clip.get("mediaId") or "").startswith("text:") and (any(crop_of(clip)) or shaped(clip))
