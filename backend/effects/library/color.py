"""Image correction and looks: a new color for each color."""
from __future__ import annotations

from ..export import draws, num

LUM = "(.2126*ld(0)+.7152*ld(1)+.0722*ld(2))"


def each(text):
    """The same statement for red, green and blue; # stands for the channel's own register."""
    return "".join(text.replace("#", "ld(%d)" % k).join(("st(%d," % k, ");")) for k in range(3))


def part(d, key, scale=.01):
    return d.vary(lambda i: d.q[i][key] * scale)


def toned(d, *keys):
    """Red, green and blue (0..1) of colors that are settings."""
    return [[num(v / 255) for v in d.color(d.q[0][key])] for key in keys]


@draws("levels")
def levels(d, src, dst):
    k = d.vary(lambda i: 1 / max(.01, (d.q[i]["white"] - d.q[i]["black"]) / 100))
    g = d.vary(lambda i: 1 / d.q[i]["gamma"])
    d.grade(src, dst, each("%s+(%s-%s)*pow(clip((#-%s)*%s,0,1),%s)" % (part(d, "low"), part(d, "high"), part(d, "low"), part(d, "black"), k, g)))


@draws("tone")
def tone(d, src, dst):
    q = d.q
    body = each("#*" + d.vary(lambda i: 2 ** (q[i]["exposure"] / 2.2)))
    body += "st(3,.2126*clip(ld(0),0,1)+.7152*clip(ld(1),0,1)+.0722*clip(ld(2),0,1));st(4,(1+%s*pow(1-ld(3),3))*(1+%s*ld(3)*ld(3)));" % (part(d, "shadows"), part(d, "highlights", .005))
    body += each("#*ld(4)") + each("clip(#*%s+(1-#)*%s,0,1)" % (d.vary(lambda i: 1 + q[i]["whites"] * .003), part(d, "blacks", .0015)))
    body += "st(3,%s);st(4,1+%s*(1-max(ld(0),max(ld(1),ld(2)))+min(ld(0),min(ld(1),ld(2)))));" % (LUM, part(d, "vibrance"))
    fade = part(d, "fade")
    d.grade(src, dst, body + each("clip(ld(3)+(#-ld(3))*ld(4),0,1)*(1-.25*%s)+.12*%s" % (fade, fade)))


@draws("balance")
def balance(d, src, dst):
    def gain(k):
        def value(i):
            t, m = d.q[i]["temp"] * .003, d.q[i]["tint"] * .002
            all3 = (1 + t + m / 2, 1 - m, 1 - t + m / 2)
            return all3[k] / (.2126 * all3[0] + .7152 * all3[1] + .0722 * all3[2])
        return lambda i: "val*%s+0.5" % num(value(i))
    d.run(src, dst, d.live("lutrgb", "", r=gain(0), g=gain(1), b=gain(2)))


@draws("bleach")
def bleach(d, src, dst):
    s = part(d, "amount")
    body = "st(3,%s);" % LUM + each("#+(if(lt(ld(3),.5),2*#*ld(3),1-2*(1-#)*(1-ld(3)))-#)*%s" % s)
    d.grade(src, dst, body + "st(3,%s);" % LUM + each("#+(ld(3)-#)*%s*.5" % s))


@draws("duotone")
def duotone(d, src, dst):
    dark, light = toned(d, "dark", "light")
    body = "st(3,clip((%s-%s)*%s+.5,0,1));" % (LUM, part(d, "middle"), part(d, "contrast"))
    d.grade(src, dst, body + "".join("st(%d,%s+(%s-%s)*ld(3));" % (k, dark[k], light[k], dark[k]) for k in range(3)))


@draws("splitTone")
def split_tone(d, src, dst):
    dark, light = toned(d, "dark", "light")
    body = "st(3,clip(%s+%s,0,1));st(4,%s);" % (LUM, part(d, "balance"), part(d, "strength", .03))
    d.grade(src, dst, body + "".join("st({k},ld({k})+({a}+({b}-{a})*ld(3)-.5)*ld(4)*ld({k})*(1-ld({k})));".format(k=k, a=dark[k], b=light[k]) for k in range(3)))


@draws("night")
def night(d, src, dst):
    body = each("#*" + d.vary(lambda i: 1 - .0075 * d.q[i]["dark"])) + "st(3,%s);" % LUM
    d.grade(src, dst, body + "".join("st({k},ld({k})+(ld(3)*{c}-ld({k}))*{b});".format(k=k, c=c, b=part(d, "blue")) for k, c in enumerate((.6, .8, 1.4))))


def steps(d, count):
    """Brightness in ``count(i)`` steps."""
    def text(i):
        return "floor(val*%d/256)*%s+0.5" % (count(i), num(255 / (count(i) - 1)))
    return d.live("lutrgb", "", r=text, g=text, b=text)


@draws("posterize")
def posterize(d, src, dst):
    d.run(src, dst, steps(d, lambda i: int(d.q[i]["steps"] + .5)))


@draws("swap")
def swap(d, src, dst):
    order = d.q[0]["order"]
    d.run(src, dst, "colorchannelmixer=" + ":".join("%s%s=%d" % (to, c, c == order[k]) for k, to in enumerate("rgb") for c in "rgb"))
