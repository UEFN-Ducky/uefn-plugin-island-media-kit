"""What compare.py looks at: small timelines of generated pictures and videos, one per effect, transition and feature.

The lists come from the plugin itself, so a new effect or transition is a case the day it lands. A case names the
clip or sequence fields it needs; while no feature has registered them it is listed as not there yet."""
from __future__ import annotations

import subprocess

from PIL import Image, ImageDraw

W, H, FPS = 1280, 720, 30
FRAMES = {"16:9": (W, H), "9:16": (H, W)}
CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain", exp=1, con=1, sat=1,
            temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
LANES = [dict(id=k, main=k == "V1", hide=False, mute=False, lock=False) for k in ("T1", "V2", "V1")]
SECONDS = 5
MEDIA = [dict(id="a", name="A", kind="image", w=W, h=H), dict(id="b", name="B", kind="image", w=W, h=H), dict(id="big", name="Big", kind="image", w=1920, h=1200),
         dict(id="green", name="Green", kind="image", w=W, h=H), dict(id="va", name="Film A", kind="video", w=W, h=H, duration=SECONDS, fps="30", has_audio=False),
         dict(id="vb", name="Film B", kind="video", w=W, h=H, duration=SECONDS, fps="30", has_audio=False)]
# How far apart, in percent, before it counts as too much. Text and thin edges are drawn by two programs, so one
# pixel of soft edge is normal there. Grain is specks: the same strength counts, not the same speck.
LIMIT = 2.0
LIMITS = dict(title=3.0, caption=4.0)
GRAIN = 4.0
# Settings that show an effect clearly where its defaults are gentle.
CLEAR = dict(shake=dict(amount=3, rotation=4), glow=dict(threshold=.4, intensity=1.2), glitch=dict(chance=80, shift=6, split=.8), grain=dict(strength=30), chroma=dict(shift=2, angle=30),
             flash=dict(repeat=.5), slow=dict(speed=12), punch=dict(amount=20))


# ---- pictures and films ----------------------------------------------------------------------------------------------

def scene(w, h, warm, step=0):
    """Soft colours, a bright spot, dark lines and small blocks; the square and the bar move with ``step``."""
    across, down = Image.linear_gradient("L").rotate(90).resize((w, h)), Image.linear_gradient("L").resize((w, h))
    low, high = ((40, 70, 150), (210, 160, 90)) if warm else ((30, 120, 90), (150, 60, 170))
    img = Image.merge("RGB", [Image.blend(across, down, .35 if n else .6).point([round(low[n] + (high[n] - low[n]) * v / 255) for v in range(256)]) for n in range(3)])
    pen = ImageDraw.Draw(img)
    for x in range(0, w, w // 8):
        pen.rectangle((x, 0, x + w // 160, h), fill=(28, 30, 40))
    pen.ellipse((w * .62, h * .12, w * .78, h * .12 + w * .16), fill=(250, 246, 232))
    for n in range(24):
        x, y = w * (.08 + n % 8 * .05), h * (.62 + n // 8 * .09)
        pen.rectangle((x, y, x + w * .03, y + h * .05), fill=((n * 53) % 230 + 20, (n * 97) % 230 + 20, (n * 151) % 230 + 20))
    x = w * .1 + (step * w / 160) % (w * .7)
    pen.rectangle((x, h * .32, x + w * .09, h * .32 + w * .09), fill=(240, 60, 50) if warm else (60, 90, 240))
    pen.rectangle((0, h - h // 60, w * ((step % 50) + 1) / 50, h), fill=(255, 220, 0))
    return img


def film(ffmpeg, path, warm):
    proc = subprocess.Popen([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "pipe:0",
                             "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libvpx-vp9", "-crf", "12", "-b:v", "0", "-deadline", "realtime", "-cpu-used", "8",
                             "-g", "15", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", str(path)], stdin=subprocess.PIPE)
    for n in range(SECONDS * FPS):
        proc.stdin.write(scene(W, H, warm, n).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("The test film could not be made")


def make_media(ffmpeg, folder):
    """{media id: file}"""
    paths = {}
    for m in MEDIA:
        paths[m["id"]] = path = folder / (m["id"] + (".webm" if m["kind"] == "video" else ".png"))
        warm = m["id"] not in ("b", "vb")
        if m["kind"] == "video":
            film(ffmpeg, path, warm)
        elif m["id"] == "green":
            img = Image.new("RGB", (W, H), (20, 190, 40))
            ImageDraw.Draw(img).ellipse((400, 90, 880, 690), fill=(205, 150, 120))
            img.save(path)
        else:
            scene(m["w"], m["h"], warm).save(path)
    return paths


# ---- cases -----------------------------------------------------------------------------------------------------------

def clip(ident="c", media="a", start=0., length=2., track="V1", **more):
    return {**CLIP, "id": ident, "mediaId": media, "track": track, "start": start, "in": 0., "out": length, **more}


def text(words="Speed run", **more):
    return {**clip("t", None, track="T1"), "kind": "text", "text": words, "font": "Geist", "weight": 800, "size": 96, "color": "var(--fg-inverse)", "ty": .5, **more}


def case(kind, name, clips, at, needs=(), aspect="16:9", **sequence):
    """at: the frames looked at. needs: registered clip fields; a sequence field is asked for by its own name."""
    return dict(kind=kind, name=name, clips=clips, frames=at, aspect=aspect, needs=[("clip", n) for n in needs] + [("sequence", n) for n in sequence], sequence=sequence, limit=GRAIN if "grain" in name.lower() else LIMITS.get(kind, LIMIT))


def every(presets, effects):
    """All cases. presets: backend/edit/presets.py; effects: the rows of the effects list."""
    still, moving = (3, 12, 24, 40), (4, 17, 30, 44)
    out = [case("base", "picture", [clip()], [5]), case("base", "large picture", [clip(media="big")], [5]), case("base", "video", [clip(media="va")], moving),
           case("base", "video at 2x", [clip(media="va", **{"in": .5, "speed": 2, "out": 4.5})], moving),
           case("base", "cover", [clip(media="big", fit="cover")], [5]), case("base", "placed, turned, mirrored", [clip(media="big", scale=.6, x=12, y=-8, rot=20, flip=True)], [5]),
           case("base", "exposure, contrast, saturation", [clip(exp=1.2, con=1.25, sat=1.5)], [5]), case("base", "warm", [clip(temp=60)], [5]), case("base", "cold", [clip(temp=-60)], [5]),
           case("base", "fades and opacity", [clip(media="b"), clip("d", track="V2", opacity=.7, fadeIn=.6, fadeOut=.6)], [6, 12, 30, 52]),
           case("base", "keyframes", [clip(media="b"), clip("d", track="V2", scale=.5, anim=[dict(t=0, x=-20, y=0, scale=1, rot=0, opacity=.4), dict(t=1.5, x=20, y=10, scale=1.5, rot=30, opacity=1, ease="inOut")])], still)]
    out += [case("blend", label, [clip(media="b"), clip("d", track="V2", blend=ident)], [5]) for ident, label in presets.BLENDS if ident != "source-over"]
    out += [case("effect", e["label"], [clip(media="va", fx=[dict(id=e["id"], seed=5, params=CLEAR.get(e["id"], {}))])], moving, ["fx"]) for e in effects]
    out += [case("older effect", e[1], [clip(media="va", effect=e[0])], moving) for e in presets.EFFECTS if e[0] != "none"]
    out += [case("upright", ident + ", " + fit, [clip(media="va", effect=ident, fit=fit)], moving, aspect="9:16") for ident in ("none", "shake", "panLeft", "panUp", "crash", "slow") for fit in ("cover", "contain")]
    keys = [dict(t=0, x=-10, scale=.8, rot=0), dict(t=1.5, x=10, scale=1.2, rot=20)]
    out += [case("moving effect", ident + ", " + name, [clip(media="b"), clip("d", "va", track="V2", effect=ident, **more)], moving) for ident in ("shake", "panLeft", "crash", "slow", "punch")
            for name, more in (("mirrored", dict(flip=True)), ("turned", dict(rot=25, scale=.7)), ("enlarged", dict(scale=1.6, x=8)), ("with keys", dict(anim=keys)))]

    def pair(kind, into, **more):
        second = dict(trans=into, transDur=.8, **more)
        return [clip(media=kind + "a" if kind else "a", length=1.), clip("d", kind + "b" if kind else "b", 1., 1.5, **second)]
    names = [(t[0], t[1]) for t in presets.TRANS if t[0] != "none"]
    during = (33, 39, 46, 52)
    out += [case("transition", label, pair("", ident), during) for ident, label in names]
    cut = [{**c, "in": c["in"] + 1, "out": c["out"] + 1} for c in pair("v", "cross")]
    out += [case("transition, both play", label, [cut[0], {**cut[1], "trans": ident, "transAlign": "center"}], (20, 27, 33, 39), ["transAlign"]) for ident, label in names]
    soft = [("wipe", dict(transDir="up", transSoft=.4)), ("iris", dict(transSoft=.5)), ("clock", dict(transDir="left", transSoft=.2)), ("diagonal", dict(transDir="left", transSoft=.3)), ("split", dict(transDir="up", transSoft=.3)),
            ("push", dict(transDir="down", transEase="inOut")), ("whip", dict(transDir="up", transEase="in"))]
    out += [case("transition, own way", ident + " " + " ".join(str(v) for v in more.values()), pair("", ident, **more), during, list(more)) for ident, more in soft]
    out += [case("outro", label, [clip(length=1.5, transOut=ident, transOutDur=.8)], (24, 30, 36, 43)) for ident, label, *_ in presets.OUTROS if ident != "none"]

    def titled(name, words="Speed run", at=(5,), needs=(), **more):
        out.append(case("title", name, [clip(), text(words, **more)], list(at), needs))
    for p in presets.TEXTP:
        titled(p["name"], **{k: v for k, v in p.items() if k not in ("id", "name", "text")}, words=p["text"])
    titled("two lines, turned, on a panel", "First line\nand a second", rot=-12, bg="color-mix(in srgb, var(--bg) 75%, transparent)", x=5, y=-6)
    titled("other alphabets", "Ünï Привіт 42%", size=80)
    titled("slow zoom", at=still, effect="slow")
    titled("crash zoom", at=(2, 5, 9, 20), effect="crash")
    titled("fades", at=(4, 9, 30, 55), fadeIn=.5, fadeOut=.5)
    titled("crossfade in", at=(4, 9, 14), trans="cross")
    titled("glow effect", fx=[dict(id="glow", params=dict(threshold=.2, intensity=1.2))], at=(5,), needs=["fx"])
    titled("blur effect", fx=[dict(id="blur", params=dict(radius=1.5))], at=(5,), needs=["fx"])
    titled("gradient, shadows, spacing", gradient=dict(stops=[[0, "#FFD400"], [1, "#FF3B80"]], angle=90), shadows=[dict(x=6, y=6, blur=4, color="#000000")], tracking=.12, needs=["gradient", "shadows", "tracking"])
    for move in ("typewriter", "highlight", "bounce", "slide", "reveal", "counter", "tracking"):
        titled("words: " + move, "Get 1500 coins now" if move == "counter" else "Get your coins now", at=(4, 9, 18, 27), needs=["tanim"], tanim=dict(kind=move, by="word", dur=1))

    ring = dict(shape="ellipse", x=.5, y=.5, w=.5, h=.7)
    out += [case("mask", "soft ellipse", [clip(media="b"), clip("d", track="V2", masks=[dict(ring, feather=8)])], [5], ["masks"]),
            case("mask", "moving, turned rectangle", [clip(media="va", masks=[dict(shape="rect", w=.3, h=.4, round=.4, keys=[dict(t=0, x=.2), dict(t=1.5, x=.8, rot=40, ease="inOut")])])], moving, ["masks"])]
    out += [case("mask", use + " inside", [clip(masks=[dict(ring, use=use, amount=60, feather=3)])], [5], ["masks"]) for use in ("blur", "pixelate", "dim")]
    out += [case("mask", "green screen", [clip(media="b"), clip("d", "green", track="V2", key=dict(type="chroma", color="#14be28"))], [5], ["key"]),
            case("shape", "crop", [clip(media="b"), clip("d", "big", track="V2", crop=dict(l=.1, t=.2, r=.25, b=.05))], [5], ["crop"]),
            case("shape", "corner pin", [clip(media="b"), clip("d", track="V2", corners=[[.1, .15], [-.2, .05], [-.05, -.2], [.05, -.05]])], [5], ["corners"]),
            case("shape", "crop and corner pin of a video", [clip(media="b"), clip("d", "va", track="V2", rot=8, scale=.8, crop=dict(l=.1, t=.1, r=.1, b=.1), corners=[[.1, 0], [-.1, .1], [0, 0], [0, -.1]])], moving, ["crop", "corners"]),
            case("shape", "stretched and slanted", [clip(media="b"), clip("d", track="V2", scale=.6, sx=1.3, sy=.8, skx=20, sky=-5)], [5], ["sx", "sy", "skx", "sky"])]
    # A clip shown in parts is one picture in the preview and several clips in the export.
    parts = dict(split=dict(kind="split", ground=False, panes=[dict(src=[.1, .1, .8, .4], dst=[0, 0, 1, .5]), dict(src=[.1, .55, .8, .4], dst=[0, .5, 1, .5])]),
                 inset=dict(kind="inset", ground=False, panes=[dict(src=[0, 0, 1, 1], dst=[0, 0, 1, 1]), dict(src=[.6, .1, .2, .2], dst=[.65, .05, .3, .3])]),
                 full=dict(kind="full", ground=True, panes=[dict(src=[0, 0, 1, 1], dst=[.2, .2, .6, .6])]))
    for kind, layout in parts.items():
        out.append(case("parts", kind, [clip(media="va", layout=layout)], moving, ["layout"]))
        out += [case("parts", kind + ", " + label, [pair("v", ident)[0], {**pair("v", ident)[1], "layout": layout}], during, ["layout"])
                for ident, label in names if ident in ("cross", "wipe", "push", "zoom", "iris", "whip", "spin", "dipBlack", "pixelate", "cube", "defocus")]
        out += [case("parts", kind + ", leaving with " + label, [clip(media="va", length=1.5, layout=layout, transOut=ident, transOutDur=.8)], (24, 30, 36, 43), ["layout"]) for ident, label, *_ in presets.OUTROS if ident in ("cross", "pixelate")]
        out += [case("parts", kind + ", " + name, [clip(media="b"), clip("d", "va", track="V2", layout=layout, **more)], moving, ["layout", *(n for n in more if n == "fx")])
                for name, more in (("half seen and fading in", dict(opacity=.6, fadeIn=.6)), ("blur effect", dict(fx=[dict(id="blur", params=dict(radius=1.5))])), ("shake", dict(effect="shake")), ("screen", dict(blend="screen")))]
    film_ = lambda **more: [clip(media="va", length=4., **more)]
    out += [case("speed", "ramp", film_(ramp=[dict(t=0, v=1), dict(t=1.5, v=3, e="smooth"), dict(t=3, v=.5)]), (6, 20, 40, 60, 80), ["ramp"]),
            case("speed", "backwards", film_(rev=True), moving, ["rev"]), case("speed", "freeze", film_(hold=[dict(t=.5, d=.6)]), (8, 18, 28, 40), ["hold"])]

    said = "Jump over the lava and grab coins".split()
    for name, style in (("Clean", {}), ("Box", dict(outline=0, bg="color-mix(in srgb, var(--bg) 75%, transparent)")), ("Highlight", dict(weight=800, size=44, mode="word", chars=26, y=.8)),
                        ("Karaoke", dict(weight=800, size=44, mode="fill", chars=26, y=.8)), ("One word", dict(font="Anton", weight=400, size=84, outline=4, mode="pop", y=.72, upper=True))):
        track = dict(id="k", name="Captions", lang="en", kind="import", show=True, style=style, cues=[dict(id="q", at=200, to=1700, text=" ".join(said), w=[n * 210 for n in range(len(said))])])
        out.append(case("caption", name, [clip()], (3, 10, 25, 44), captions=dict(tracks=[track])))
    return out
