"""Taking a colour or a brightness out of a clip: ``clip.key``.

{on, type: chroma|luma, color "#rrggbb", tol, soft, spill, choke (each 0..100), bright}
chroma  pixels near ``color`` go: ``tol`` is how near, ``soft`` how gently it ends. ``spill`` takes the colour's
        shine off what stays, ``choke`` makes the edge tighter.
luma    dark pixels go up to ``tol`` percent brightness; ``bright``: the bright ones go instead.
The measure is the distance in the Cb/Cr plane of BT.709, averaged over 3 x 3 pixels. ui/masks.js computes the same."""
from __future__ import annotations

import re

from . import shapes, track

TYPES = ("chroma", "luma")
DEFAULTS = dict(color="#00ff00", tol=35, soft=15, spill=100, choke=10)


def checked(value):
    if set(value) - {"on", "type", "bright", *DEFAULTS}:
        raise ValueError("key takes on, type, color, tol, soft, spill, choke and bright.")
    if not value:
        return {}
    kind = value.get("type", "chroma")
    if kind not in TYPES:
        raise ValueError("key type is chroma or luma.")
    out = dict(type=kind)
    for flag, default in (("on", True), ("bright", False)):
        if not isinstance(value.get(flag, default), bool):
            raise ValueError("key %s is true or false." % flag)
        if value.get(flag, default) != default:
            out[flag] = value[flag]
    color = str(value.get("color", DEFAULTS["color"])).lower()
    if not re.fullmatch(r"#[0-9a-f]{6}", color):
        raise ValueError("key color is like #00ff00.")
    if color != DEFAULTS["color"]:
        out["color"] = color
    for name in ("tol", "soft", "spill", "choke"):
        number = track._num("key " + name, value.get(name, DEFAULTS[name]), 0, 100)
        if number != DEFAULTS[name]:
            out[name] = number
    return out


def rgb(color):
    return tuple(int(color[n:n + 2], 16) for n in (1, 3, 5))


def chroma(r, g, b):
    """Cb and Cr of a colour, BT.709 in video range, 0..255."""
    return (128 + 224 / 255 * (-.114572 * r - .385428 * g + .5 * b), 128 + 224 / 255 * (.5 * r - .454153 * g - .045847 * b))


def spill_of(color):
    """Which channel shines: only green and blue screens leave a shine that can be told from skin."""
    r, g, b = rgb(color)
    return "green" if g > r and g >= b else "blue" if b > r else ""


def layer(clip, ctx):
    """Export stage "source": the key's matte becomes the clip's transparency."""
    key = clip.get("key") or {}
    if not key or key.get("on") is False:
        return []
    k = {**DEFAULTS, **key}
    choke = k["choke"] / 100 * .9
    tight = "lut=y='clip((val/255-{0:.4f})/{1:.4f},0,1)*255'".format(choke, 1 - choke)
    # Full precision outside: only the matte comes from the YUV copy.
    video = "scale=out_color_matrix=bt709:out_range=tv,format=yuva444p"
    if k["type"] == "luma":
        low, soft = k["tol"] / 100, max(.004, k["soft"] / 100)
        level = "clip(((val-16)/219-%.4f)/%.4f,0,1)" % (1 - low - soft if k.get("bright") else low, soft)
        matte = video + ",extractplanes=y,lut=y='%s*255'" % ("(1-" + level + ")" if k.get("bright") else level)
    else:
        u, v = (min(255, max(0, round(c))) for c in chroma(*rgb(k["color"])))
        matte = video + ",chromakey=color=0x%02x%02x%02x:yuv=1:similarity=%.5f:blend=%.5f,alphaextract" % (128, u, v, max(.00001, k["tol"] / 200), k["soft"] / 200)
    shine = spill_of(k["color"]) if k["type"] == "chroma" and k["spill"] else ""

    def wire(graph, src, dst):
        picture, seen, copy, mask = (ctx.label() for _ in range(4))
        graph.append("[%s]format=rgba,split=3[%s][%s][%s]" % (src, picture, seen, copy))
        graph.append("[%s]%s,format=gray,%s[%s]" % (copy, matte, tight, mask))
        out = ctx.label() if shine else dst
        shapes.masked(graph, picture, seen, "[%s]" % mask, out, ctx.label)
        if shine:
            graph.append("[%s]despill=type=%s:mix=0.5:expand=0:red=0:green=%.4f:blue=%.4f[%s]" % (
                out, shine, *(-k["spill"] / 100 if shine == name else 0 for name in ("green", "blue")), dst))
    return [wire]
