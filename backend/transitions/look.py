"""Direction, ease and softness of a transition as ffmpeg expressions. Left at their defaults a transition keeps
the look it always had; ui/transitions.js draws the same curves."""
from __future__ import annotations

DIRECTIONS = ("left", "right", "up", "down")
EASES = ("linear", "in", "out", "inOut")
VECTOR = dict(left=(-1, 0), right=(1, 0), up=(0, -1), down=(0, 1))
# The way each transition goes when no direction is chosen: where the new picture, or its edge, travels.
NATURAL = dict(slide="left", push="left", whip="left", slideRight="right", slideUp="up", slideDown="down",
               wipe="right", wipeDown="down", wipeLeft="left", wipeUp="up", split="right", diagonal="right", clock="right")
MOVES = ("slide", "push", "whip", "slideRight", "slideUp", "slideDown")
LINEAR = ("wipe", "wipeDown", "wipeLeft", "wipeUp")
SOFT = LINEAR + ("split", "diagonal", "clock", "iris")


def n(value):
    return format(float(value), ".12g")


def eased(k, mode, power=3):
    if mode == "linear":
        return "(" + k + ")"
    if mode == "in":
        return "pow(" + k + "," + str(power) + ")"
    if mode == "inOut":
        return "(pow(" + k + ",2)*(3-2*(" + k + ")))"
    return "(1-pow(1-(" + k + ")," + str(power) + "))"


def direction(name, chosen=""):
    return chosen if chosen in VECTOR else NATURAL.get(name, "")


def arrival(name, chosen, e, w, h):
    """x and y of the picture coming in; e goes 0 to 1."""
    dx, dy = VECTOR[direction(name, chosen)]
    return tuple("(1-" + e + ")*" + n(-d * size) if d else "0" for d, size in ((dx, w), (dy, h)))


def departure(name, chosen, e, w, h):
    """x and y of the picture that is pushed out."""
    dx, dy = VECTOR[direction(name, chosen)]
    return tuple(e + "*" + n(d * size) if d else "0" for d, size in ((dx, w), (dy, h)))


def mask(name, chosen, soft, e, w, h):
    """(width, height, scaling, expression 0..1) of a reveal: a point shows once the edge has passed it."""
    way = direction(name, chosen)
    px, py = "((X+0.5)/W)", "((Y+0.5)/H)"
    quarter = str(max(2, -(-w // 4))), str(max(2, -(-h // 4)))
    if name in LINEAR:
        across = way in ("left", "right")
        where = px if across else py
        if way in ("left", "up"):
            where = "(1-" + where + ")"
        size = (str(w), "1") if across else ("1", str(h))
    elif name == "split":
        across = way in ("left", "right")
        where = "(abs(" + (px if across else py) + "-0.5)*2)"
        size = (str(w), "1") if across else ("1", str(h))
    elif name == "diagonal":
        where = "(((" + ("1-" + px if way == "left" else px) + ")+(" + ("1-" + py if way == "up" else py) + "))/2)"
        size = quarter
    elif name == "clock":
        x = "((" + px + "-0.5)*" + n(-w if way == "left" else w) + ")"
        where = "(mod(atan2(" + x + ",-(" + py + "-0.5)*" + n(h) + ")+2*PI,2*PI)/(2*PI))"
        size = quarter
    else:
        where = "(hypot((" + px + "-0.5)*" + n(w) + ",(" + py + "-0.5)*" + n(h) + ")/" + n((w * w + h * h) ** .5 / 2) + ")"
        size = quarter
    if soft > 0:
        value = "clip((" + e + "*" + n(1 + soft) + "-" + where + ")/" + n(soft) + ",0,1)"
    else:
        value = "lt(" + where + "," + e + ")"
    return size[0], size[1], "neighbor" if "1" in size else "bilinear", value
