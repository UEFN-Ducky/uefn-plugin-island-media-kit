"""The transition families: each look is one row of short expressions, the same in ui/transitions.js (LOOKS) and here,
where they become ffmpeg filters.

A row: name, label, glyph, family and a dict of
    pos     when a point of the new picture shows, 0 first to 1 last. x and y run 0..1 across the frame, turned so
            that "right" is the plain case; a is width by height; l is the brightness of the new picture there
    soft    how wide the edge of pos fades; edge: a white rim that wide in front of it
    fade    "cross" or "cut" (at the half) when there is no pos
    in, out what the new and the old picture do: zoom, wide, tall (times), turn (degrees), x, y, blur, shift (parts
            of the frame's size; shift pulls red and blue apart)
    veil    how strongly a colour lies over both; color: which
    way     the direction it takes by itself; ways: the ones it can take
    curve   its own ease
In every one but pos: k is time 0..1, e the eased time, dx and dy the direction."""
from __future__ import annotations

import math
import re

from .look import VECTOR, eased, n

FAMILIES = (("clean", "Clean"), ("directional", "Directional"), ("camera", "Camera"), ("graphic", "Graphic"), ("signal", "Signal"))


def _rnd(a, b):
    return "mod(abs(sin((%s)*127.1+(%s)*311.7)*43758.5453),1)" % (a, b)


RAD = "(hypot((x-0.5)*a,y-0.5)/(hypot(a,1)/2))"
ANG = "(mod(atan2(x-0.5,0.5-y)+2*PI,2*PI)/(2*PI))"
STAR = "PI/5*(1-abs(mod(" + ANG + "*5,1)*2-1))"     # the angle to the nearest of five tips
BELL = "(1-abs(2*k-1))"
U, V = "min(1,2*k)", "min(1,max(0,2-2*k))"
ALL, SIDES, UPRIGHT = ("left", "right", "up", "down"), ("left", "right"), ("right", "down")


def _drop(x, y):
    return "hypot((x-%s)*a,y-%s)" % (x, y)


ROWS = (
    ("dipColor", "Dip to colour", "◍", "clean", dict(fade="cut", veil=BELL, color="#000000")),
    ("filmDissolve", "Film dissolve", "▒", "clean", dict(pos="1-l", soft=1, curve="linear")),
    ("lightFade", "Light fade", "☀", "clean", dict(fade="cross", curve="linear", veil="0.6*" + BELL, color="#ffffff")),
    ("flash", "Flash", "✸", "clean", dict(fade="cut", veil="pow(" + BELL + ",2)", color="#ffffff")),
    ("defocus", "Defocus", "◌", "clean", dict(fade="cross", curve="linear", out={"blur": "0.02*k"}, **{"in": {"blur": "0.02*(1-k)"}})),
    ("lumaReveal", "Brightness reveal", "◑", "clean", dict(pos="l", soft=.15)),

    ("uncover", "Uncover", "⇤", "directional", dict(pos="x", way="left", ways=ALL, out={"x": "dx*e", "y": "dy*e"})),
    ("blinds", "Blinds", "▥", "directional", dict(pos="mod(x*8,1)", way="right", ways=ALL)),
    ("blindsDiagonal", "Diagonal blinds", "▨", "directional", dict(pos="mod((x*a+y)*4,1)", way="right", ways=SIDES)),
    ("checker", "Checker", "▚", "directional", dict(pos="(mod(floor(x*8)+floor(y*8/a),2)+mod(x*8,1))/2", way="right", ways=ALL)),
    ("doorsIn", "Close in", "⇥", "directional", dict(pos="1-abs(x-0.5)*2", way="right", ways=UPRIGHT)),
    ("bands", "Band slide", "☰", "directional", dict(pos="if(lt(mod(floor(y*6),2),1),x,1-x)", way="right", ways=UPRIGHT)),
    ("gradientWipe", "Gradient wipe", "◧", "directional", dict(pos="x", soft=.6, way="right", ways=ALL)),
    ("wave", "Wave", "∿", "directional", dict(pos="x*0.8+0.1+0.1*sin(y*4*PI)", way="right", ways=ALL)),
    ("zigzag", "Zigzag", "⩘", "directional", dict(pos="x*0.85+0.15*abs(mod(y*5,1)*2-1)", way="right", ways=ALL)),
    ("windmill", "Windmill", "✣", "directional", dict(pos="mod(" + ANG + "*4,1)", way="right", ways=SIDES)),
    ("irisIn", "Iris in", "◉", "directional", dict(pos="1-" + RAD)),
    ("stairs", "Stairs", "▟", "directional", dict(pos="(x+floor(y*6)/5)/2", way="right", ways=SIDES)),

    ("whipTilt", "Whip tilt", "⇡", "camera", dict(way="up", ways=ALL, curve="out", power=5, out={"x": "dx*e", "y": "dy*e", "blur": "0.012*lt(k,0.7)"},
                                                 **{"in": {"x": "0-dx*(1-e)", "y": "0-dy*(1-e)", "blur": "0.012*lt(k,0.7)"}})),
    ("snapZoom", "Snap zoom", "⤢", "camera", dict(fade="cut", out={"zoom": "1+1.5*pow(" + U + ",3)", "blur": "0.015*" + U},
                                                 **{"in": {"zoom": "1+1.5*pow(" + V + ",3)", "blur": "0.015*" + V}})),
    ("zoomThrough", "Zoom through", "⊙", "camera", dict(fade="cross", curve="in", out={"zoom": "1+1.4*e"}, **{"in": {"zoom": "0.6+0.4*e"}})),
    ("shakeCut", "Shake cut", "≋", "camera", dict(fade="cut", **{side: {"zoom": "1+0.12*" + BELL, "x": "0.03*sin(k*40)*" + BELL, "y": "0.04*cos(k*53)*" + BELL}
                                                               for side in ("in", "out")})),
    ("roll", "Roll", "↻", "camera", dict(fade="cut", out={"turn": "90*pow(" + U + ",3)", "zoom": "1+0.8*pow(" + U + ",3)"},
                                        **{"in": {"turn": "0-90*pow(" + V + ",3)", "zoom": "1+0.8*pow(" + V + ",3)"}})),
    ("flip", "Flip", "⇋", "camera", dict(fade="cut", out={"wide": "1-" + U}, **{"in": {"wide": "1-" + V}})),
    ("cube", "Cube", "⬓", "camera", dict(way="left", ways=SIDES, out={"wide": "1-e", "x": "dx*e/2"}, **{"in": {"wide": "e", "x": "0-dx*(1-e)/2"}})),
    ("pageTurn", "Page turn", "◨", "camera", dict(pos="x", way="left", ways=SIDES, out={"wide": "1-e", "x": "dx*e/2"})),
    ("pushZoom", "Push and zoom", "⇉", "camera", dict(way="left", ways=ALL, out={"x": "dx*e", "y": "dy*e", "zoom": "1-0.2*e"},
                                                     **{"in": {"x": "0-dx*(1-e)", "y": "0-dy*(1-e)", "zoom": "0.8+0.2*e"}})),

    ("diamond", "Diamond", "◆", "graphic", dict(pos="(abs(x-0.5)*a+abs(y-0.5))/(a/2+0.5)")),
    ("square", "Square", "■", "graphic", dict(pos="max(abs(x-0.5)*a,abs(y-0.5))/(max(a,1)/2)")),
    ("star", "Star", "★", "graphic", dict(pos="0.4*" + RAD + "*(cos(" + STAR + ")+2.876*sin(" + STAR + "))")),
    ("hexagon", "Hexagon", "⬢", "graphic", dict(pos="max(abs(x-0.5)*a*0.866+abs(y-0.5)*0.5,abs(y-0.5))/max(a*0.433+0.25,0.5)")),
    ("plus", "Plus", "✚", "graphic", dict(pos="min(abs(x-0.5)*a,abs(y-0.5))/(min(a,1)/2)")),
    ("ink", "Ink spread", "✺", "graphic", dict(pos=RAD + "*(0.72+0.07*(2+sin(" + ANG + "*10*PI)+sin(" + ANG + "*22*PI+2)))", soft=.08)),
    ("inkDrops", "Ink drops", "∴", "graphic", dict(pos="min(1,min(min(%s,%s),min(%s,%s))/(0.36*max(a,1)))*(0.85+0.15*sin(x*20)*sin(y*17))"
                                                  % (_drop(.2, .3), _drop(.7, .25), _drop(.35, .8), _drop(.85, .7)), soft=.06)),
    ("brush", "Brush stroke", "≡", "graphic", dict(pos="(floor(y*5)+0.9*if(lt(mod(floor(y*5),2),1),x,1-x)+0.1*" + _rnd("floor(y*60)", "3") + ")/5", soft=.03)),
    ("paper", "Ripped paper", "⌇", "graphic", dict(pos="x*0.9+0.1*(0.5+0.2*sin(y*19)+0.2*sin(y*47+1)+0.1*sin(y*131))", edge=.03, way="right", ways=ALL)),
    ("tiles", "Tiles", "▦", "graphic", dict(pos=_rnd("floor(x*10)", "floor(y*10/a)"), soft=.25)),
    ("tilesWave", "Tile wave", "▩", "graphic", dict(pos="0.35*(floor(x*10)/10+floor(y*10/a)*a/10)+0.3*mod(x*10,1)", way="right", ways=ALL)),
    ("mosaic", "Mosaic", "⣿", "graphic", dict(pos=_rnd("floor(x*32)", "floor(y*32/a)"))),
    ("spiral", "Spiral", "◎", "graphic", dict(pos="mod(" + ANG + "+" + RAD + "*2,1)*0.5+" + RAD + "*0.5", way="right", ways=SIDES)),
    ("rings", "Rings", "⊚", "graphic", dict(pos="mod(" + RAD + "*5,1)")),
    ("clouds", "Clouds", "☁", "graphic", dict(pos="0.5+0.17*sin(x*9+2*sin(y*5))+0.17*sin(y*11+2*sin(x*7+1))+0.16*sin((x+y)*13)", soft=.3)),

    ("rgbSplit", "Colour split", "⋮", "signal", dict(fade="cut", out={"shift": "0.03*" + BELL}, **{"in": {"shift": "0.03*" + BELL}})),
    ("scan", "Scan wipe", "☷", "signal", dict(pos="x*0.9+0.1*mod(floor(x*40),2)", edge=.03, way="down", ways=ALL)),
    ("glitchCut", "Glitch cut", "ϟ", "signal", dict(fade="cut", **{side: {"shift": "0.04*" + BELL + "*" + _rnd("floor(k*8)", "1"),
                                                                       "x": "0.1*" + BELL + "*(" + _rnd("floor(k*8)", "5") + "-0.5)"} for side in ("in", "out")})),
    ("tvOff", "TV off", "▬", "signal", dict(fade="cut", out={"tall": "1-" + U}, **{"in": {"tall": "1-" + V}})),
    ("pixelBurst", "Pixel burst", "⁘", "signal", dict(pos=RAD + "*0.6+0.4*" + _rnd("floor(x*40)", "floor(y*40/a)"))),
    ("shatter", "Shatter", "◭", "signal", dict(pos="0.3*x+0.7*" + _rnd("floor(x*7+y*3)", "floor(y*6-x*4)"), way="right", ways=SIDES)),
    ("dropout", "Signal dropout", "▤", "signal", dict(pos="0.15*x+0.85*" + _rnd("floor(y*40)", "1"))),
)
LOOKS = {row[0]: dict(row[4], label=row[1], glyph=row[2], family=row[3]) for row in ROWS}
NAMES = tuple(LOOKS)
_WORD = re.compile(r"\b(x|y|a|l|k|e|dx|dy)\b")


def fill(text, **values):
    return _WORD.sub(lambda m: "(" + values[m.group(1)] + ")", text)


def value(text, **values):
    """The expression worked out in Python, for a blur or a shift frame by frame and for the tests."""
    env = dict(sin=math.sin, cos=math.cos, abs=abs, min=min, max=max, pow=math.pow, hypot=math.hypot, atan2=math.atan2, floor=math.floor,
               mod=lambda p, q: math.fmod(p, q), lt=lambda p, q: float(p < q), if_=lambda c, p, q: p if c else q, PI=math.pi, __builtins__={})
    return float(eval(re.sub(r"\bif\(", "if_(", text), env, dict(values)))


def ease_of(name, chosen):
    look = LOOKS[name]
    return chosen or look.get("curve", "inOut"), look.get("power", 3)


def ease_value(k, mode, power=3):
    return k if mode == "linear" else k ** power if mode == "in" else k * k * (3 - 2 * k) if mode == "inOut" else 1 - (1 - k) ** power


def way_of(name, chosen):
    look = LOOKS[name]
    if chosen in look.get("ways", ()):
        return chosen
    # Up is down's axis for a look that opens both ways at once, left is right's.
    twin = dict(left="right", up="down").get(chosen)
    return twin if twin in look.get("ways", ()) and look["ways"] == UPRIGHT else look.get("way", "right")


def turned(way, x, y, a):
    """x, y and the shape of the frame for a pos expression, turned to the direction."""
    if way == "left":
        return "(1-" + x + ")", y, a
    if way == "down":
        return y, x, "(1/" + a + ")"
    if way == "up":
        return "(1-" + y + ")", x, "(1/" + a + ")"
    return x, y, a


def by_frame(name, node, start, dur, fps, extent, fixed="", **options):
    """A filter that knows no clock, with an exact value for every frame of the window. An option is progress 0..1 -> text;
    its values are sent as commands, half a frame ahead. node: a name no other filter of the graph has."""
    rate, node = float(fps), name + "@" + node
    first = max(0, math.ceil(start * rate - 1e-6))
    last = max(first + 1, math.ceil(min(start + dur, float(extent)) * rate - 1e-6))
    rows = [{key: give(min(1., max(0., (m / rate - start) / dur))) for key, give in options.items()} for m in range(first, last)]
    sent = []
    for i in range(1, len(rows)):
        # All options go together: gblur keeps its first height when only the width is sent.
        if rows[i] != rows[i - 1]:
            sent.append(n((first + i - .5) / rate) + " " + ",".join(node + " " + key + " " + text for key, text in rows[i].items()))
    made = node + "=" + ":".join(filter(None, (fixed, *(key + "=" + text for key, text in rows[0].items()))))
    made += ":enable='gte(t," + n(max(0, start)) + ")*lt(t," + n(start + dur) + ")'"
    return ("sendcmd=c='" + ";".join(sent) + "'," if sent else "") + made


def focus(node, start, dur, fps, extent, sigma):
    """Out of focus by sigma(progress) pixels, like the blur of a canvas; colours count by their alpha."""
    def size(k):
        return format(max(0., sigma(k)), ".3f")
    during = ":enable='gte(t," + n(max(0, start)) + ")*lt(t," + n(start + dur) + ")'"
    return ["premultiply=inplace=1" + during, by_frame("gblur", node, start, dur, fps, extent, "steps=3", sigma=size, sigmaV=size), "unpremultiply=inplace=1" + during]


class Window:
    """The time of one transition on the output clock, in both spellings ffmpeg filters use."""

    def __init__(self, name, way, curve, start, dur, w, h, fps, extent):
        self.look, self.way, self.start, self.dur, self.w, self.h, self.fps, self.extent = LOOKS[name], way_of(name, way), start, dur, w, h, fps, extent
        self.mode, self.power = ease_of(name, curve)
        self.vector = VECTOR[self.way]
        self.enable = "gte(t," + n(max(0, start)) + ")*lt(t," + n(start + dur) + ")"

    def text(self, expression, clock="t"):
        k = "min(1,max(0,(" + clock + "-" + n(self.start) + ")/" + n(self.dur) + "))"
        return fill(expression, k=k, e=eased(k, self.mode, self.power), dx=n(self.vector[0]), dy=n(self.vector[1]))

    def at(self, expression, k):
        return value(expression, k=k, e=ease_value(k, self.mode, self.power), dx=self.vector[0], dy=self.vector[1])

    def motion(self, side, node):
        """(filters, x, y, resized) of one picture."""
        move, out = self.look.get(side) or {}, []
        when = self.start, self.dur, self.fps, self.extent
        if "shift" in move:
            def apart(k):
                return min(255, math.floor(self.at(move["shift"], k) * self.w + .5))
            out.append(by_frame("rgbashift", node + "rgb", *when, rh=lambda k: str(apart(k)), bh=lambda k: str(-apart(k))))
        if "blur" in move:
            def sigma(k):
                size = self.at(move["blur"], k) * self.w
                return size * .6 if size >= 1 else 0
            out += focus(node + "foc", *when, sigma)
        if "turn" in move:
            out.append("rotate=a='(" + self.text(move["turn"]) + ")*PI/180':c=black@0")
        resized = any(key in move for key in ("zoom", "wide", "tall"))
        if resized:
            zoom = move.get("zoom", "1")
            size = ["max(2,floor(" + str(full) + "*(" + self.text(zoom) + ")*(" + self.text(move.get(key, "1")) + ")/2+0.25)*2)" for key, full in (("wide", self.w), ("tall", self.h))]
            out.append("scale=w='" + size[0] + "':h='" + size[1] + "':eval=frame:flags=bilinear")
        return out, *("(" + self.text(move[key]) + ")*" + n(full) if key in move else "0" for key, full in (("x", self.w), ("y", self.h))), resized


def reveal(window, soft, ahead=0., clock="T", light=""):
    """0..1 for a point of the mask plane; ahead: the rim runs in front by that much."""
    look = window.look
    x, y, a = turned(window.way, "((X+0.5)/W)", "((Y+0.5)/H)", n(window.w / window.h))
    pos = fill(look["pos"], x=x, y=y, a=a, l=light)
    s, edge = max(soft or look.get("soft", 0), .004), look.get("edge", 0)
    return "clip((" + window.text("e", clock) + "*" + n(1 + s + edge) + "-(" + pos + ")-" + n(edge - ahead) + ")/" + n(s) + ",0,1)"


def place(x, y, resized):
    """An overlay position from offsets; a resized picture stays centred."""
    return tuple("(" + big + "-" + small + ")/2+" + v for v, big, small in ((x, "W", "w"), (y, "H", "h"))) if resized else (x, y)


def whole(position):
    """The pixel an overlay goes to, up from three quarters: whole and half values are common, and with the edge
    there a sum that is off in its last digit would land on another pixel than the panel's."""
    return position if position == "0" else "floor(" + position + "+0.25)"


def leave(graph, layer, output, name, way, curve, start, dur, w, h, fps, extent):
    """The old picture on its way out: writes output, returns (x, y, resized)."""
    filters, x, y, resized = Window(name, way, curve, start, dur, w, h, fps, extent).motion("out", output)
    graph.append("[" + layer + "]" + (",".join(filters) or "null") + "[" + output + "]")
    return x, y, resized


def enter(graph, layer, output, current, name, clip, prefix, start, dur, w, h, fps, extent, masked):
    """The new picture coming in. Returns (current with the rim on it, x, y, resized)."""
    window = Window(name, clip.get("transDir") or "", clip.get("transEase") or "", start, dur, w, h, fps, extent)
    look, soft = window.look, float(clip.get("transSoft") or 0)
    # The reveal is worked out on a quarter of the pixels; a small frame keeps all of its own.
    less = max(1, min(4, min(w, h) // 180))
    quarter = max(2, -(-w // less)), max(2, -(-h // less))
    shown = prefix + "lk"
    if "pos" not in look:
        gate = {"cut": "gte(" + window.text("k", "T") + ",0.5)", "cross": window.text("e", "T")}.get(look.get("fade"))
        shown = masked(graph, layer, shown, prefix + "lf", 2, 2, "neighbor", gate, w, h, fps, extent, start, dur) if gate else layer
    elif re.search(r"\bl\b", look["pos"]):
        # The mask is the picture's own brightness: a small grey copy of it, white once the transition is over.
        keep, base, copy, plane, both = (prefix + "ll" + x for x in "kbcpx")
        end = n(start + dur)
        graph.append("[" + layer + "]split=3[" + keep + "][" + base + "][" + copy + "]")
        graph.append("[" + copy + "]scale=" + str(quarter[0]) + ":" + str(quarter[1]) + ",format=gray,geq=lum='255*(" + reveal(window, soft, light="lum(X,Y)/255")
                     + ")':enable='lt(t," + end + ")',lut=c0=255:enable='gte(t," + end + ")',scale=" + str(w) + ":" + str(h) + ":flags=bilinear[" + plane + "]")
        graph.append("[" + keep + "]alphaextract[" + keep + "a]")
        graph.append("[" + keep + "a][" + plane + "]blend=all_mode=multiply:shortest=1[" + both + "]")
        graph.append("[" + base + "][" + both + "]alphamerge[" + shown + "]")
    else:
        shown = masked(graph, layer, shown, prefix + "lm", *quarter, "bilinear", reveal(window, soft), w, h, fps, extent, start, dur)
        if look.get("edge"):
            rim, under = prefix + "lr", prefix + "lu"
            graph.append("color=c=0xffffff:s=" + str(quarter[0]) + "x" + str(quarter[1]) + ":r=" + str(fps) + ":d=" + n(extent)
                         + ",format=rgba,geq=r='255':g='255':b='255':a='255*" + reveal(window, soft, look["edge"]) + "':enable='" + window.enable + "',scale=" + str(w) + ":" + str(h) + ":flags=bilinear[" + rim + "]")
            graph.append("[" + current + "][" + rim + "]overlay=0:0:format=auto:eof_action=pass:repeatlast=0:enable='" + window.enable + "'[" + under + "]")
            current = under
    filters, x, y, resized = window.motion("in", output)
    graph.append("[" + shown + "]" + (",".join(filters) or "null") + "[" + output + "]")
    return current, x, y, resized


def veil(graph, current, output, name, clip, prefix, start, dur, w, h, fps, extent):
    """The colour over both pictures; returns the label to go on with."""
    look = LOOKS[name]
    if "veil" not in look:
        return current
    window = Window(name, "", clip.get("transEase") or "", start, dur, w, h, fps, extent)
    color = "0x" + (clip.get("transColor") or look["color"])[1:]
    tone = prefix + "lv"
    graph.append("color=c=" + color + ":s=2x2:r=" + str(fps) + ":d=" + n(extent) + ",format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*clip(" + window.text(look["veil"], "T")
                 + ",0,1)',scale=" + str(w) + ":" + str(h) + ":flags=neighbor[" + tone + "]")
    graph.append("[" + current + "][" + tone + "]overlay=0:0:format=auto:eof_action=pass:repeatlast=0:enable='" + window.enable + "'[" + output + "]")
    return output


def color(value):
    if value and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("transColor is a colour like #1a2b3c")
    return value.lower()
