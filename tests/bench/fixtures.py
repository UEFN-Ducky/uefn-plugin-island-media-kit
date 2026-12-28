"""The seven benchmark fixtures: generated recordings and the timelines cut from them.

Every recording is an ffmpeg test pattern (no footage to clear) with a white flash in the top left
corner and a click in the sound at the same moment, so an export can be checked for drift.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

CLIP = dict(speed=1, volume=1, muted=False, fadeIn=0, fadeOut=0, opacity=1, scale=1, x=0, y=0, rot=0, flip=False, fit="contain",
            exp=1, con=1, sat=1, temp=0, blend="source-over", effect="none", trans="none", transDur=.5, transOut="none", transOutDur=.5)
TITLE = dict(kind="text", mediaId=None, text="SKY RUSH", font="Bungee", weight=400, size=104, color="var(--amber)", outline=7,
             outlineColor="var(--blue)", ty=.5, align="center")
CAPTION = dict(kind="text", mediaId=None, text="Speedrun route", font="Geist", weight=700, size=38, color="var(--fg-inverse)",
               bg="color-mix(in srgb, var(--bg) 75%, transparent)", align="center", ty=.85)
SPIN = [dict(t=0, rot=-8, scale=.9), dict(t=.8, rot=8, scale=1.1, ease="inOut"), dict(t=1.6, rot=-8, scale=.9, ease="inOut")]
# A title zooming for longer than this only repeats the same work (one picture per frame).
ZOOM_SECONDS = 2


def recording(size, rate, seconds, every=1, keep="", bitrate="16M"):
    """ffmpeg arguments of one recording; ``every`` = seconds between two flashes, ``keep`` = a frame filter (variable rate)."""
    w, h = size
    box = "drawbox=x=0:y=0:w=%d:h=%d:t=fill:color=" % (w // 12, h // 6)
    picture = ("testsrc2=s=%dx%d:r=%s:d=%s,noise=alls=10:allf=t:all_seed=7," % (w, h, rate, seconds)
               + box + "black," + box + "white:enable='lt(mod(t+0.0005,%s),0.05)'" % every + keep)
    sound = ("aevalsrc=exprs='0.05*sin(2*PI*220*t)+0.8*sin(2*PI*1000*t)*lt(mod(t,%s),0.02)':s=48000:d=%s" % (every, seconds))
    return ["-f", "lavfi", "-i", picture, "-f", "lavfi", "-i", sound, "-c:v", "libopenh264", "-b:v", bitrate, "-pix_fmt", "yuv420p",
            "-g", "60", "-fps_mode", "vfr", "-c:a", "aac", "-b:a", "192k"]


def recordings(seconds, long_seconds):
    s = seconds + 1  # a little more than the timelines use
    return {
        "gameplay.mp4": recording((1920, 1080), "60", s),
        "uhd.mp4": recording((3840, 2160), "30", s, bitrate="40M"),
        # A phone clip: upright, with frames missing at an uneven beat.
        "phone-vfr.mp4": recording((1080, 1920), "60", s, keep=",select='mod(n,5)*mod(n+3,7)'"),
        "ntsc-2997.mp4": recording((1280, 720), "30000/1001", s),
        "ntsc-5994.mp4": recording((1280, 720), "60000/1001", s),
        "session.mp4": recording((640, 360), "30", long_seconds, every=5, bitrate="700k"),
        "session-mic.m4a": ["-f", "lavfi", "-i", "aevalsrc=exprs='0.8*sin(2*PI*1000*t)*lt(mod(t,5),0.02)':s=48000:d=%s" % long_seconds,
                            "-c:a", "aac", "-b:a", "96k"],
        "subject.png": ["-f", "lavfi", "-i", "color=c=orange:s=720x720:d=1,format=rgba,geq=r='255':g='X/3':b='60':"
                        "a='255*clip((330-hypot(X-360,Y-360))/8,0,1)'", "-frames:v", "1"],
    }


def make(ffmpeg, folder, seconds, long_seconds, names):
    """Generate the named recordings once; returns {name: path} and {name: sha256}."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths, hashes = {}, {}
    for name, args in recordings(seconds, long_seconds).items():
        if name not in names:
            continue
        key = hashlib.sha256(json.dumps([str(ffmpeg), args]).encode()).hexdigest()[:12]
        path = folder / (key + "-" + name)
        if not path.is_file():
            part = path.with_name("part-" + path.name)
            subprocess.run([str(ffmpeg), "-v", "error", "-y", *args, str(part)], check=True, stdin=subprocess.DEVNULL)
            part.replace(path)
        paths[name] = path
        with path.open("rb") as stream:
            hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return paths, hashes


def clip(cid, media, start, seconds, track="V1", at=0, **fields):
    """One full clip; ``seconds`` is its length on the timeline."""
    row = dict(CLIP, id=cid, mediaId=media, track=track, start=start, **{"in": at})
    row.update(fields)
    row["out"] = row["in"] + seconds * row["speed"]
    return row


def sequence(clips, lanes=("V1",), aspect="16:9", sid="bench", **fields):
    rows = [dict(id=name, main=name == "V1", hide=False, mute=False, lock=False) for name in lanes]
    return dict(dict(id=sid, name=sid, clips=clips, markers=[], inPt=None, outPt=None, vMode="trailer", target=24, ga={}, lanes=rows,
                     aspect=aspect), **fields)


def case(cid, fixture, label, sequences, media, kind="mp4", resolution=1080, sync=False, frames=(), **extra):
    """``frames``: seconds whose pictures are compared; ``sync``: flashes and clicks are both in the export."""
    return dict(id=cid, fixture=fixture, label=label, sequences=sequences, media=list(media), kind=kind, resolution=resolution,
                sync=sync, frames=[round(t, 4) for t in frames], **extra)


def around(cut, rate=60.):
    return [cut - 1 / rate, cut, cut + 1 / rate]


def cases(seconds=30, long_seconds=3600):
    """Every timed configuration, in the order of the seven fixtures."""
    s, game = float(seconds), "gameplay.mp4"
    end = s - 1 / 60
    whole = [0, s / 2, end]
    zoom = min(s, ZOOM_SECONDS)

    def base(**fields):
        return clip("game", game, 0, s, **fields)

    def titled(**fields):
        return sequence([base(), clip("title", None, 0, s, "T1", **{**TITLE, **fields})], ("T1", "V1"))

    out = [
        case("gameplay", "1 Gameplay, no effects", "1080p60", [sequence([base()])], [game], sync=True, frames=whole, preview="play"),
        case("title-static", "2 Titles", "outlined title", [titled()], [game], frames=whole),
        case("title-moving", "2 Titles", "title with keyframes", [titled(anim=SPIN)], [game], frames=[0, .8, *whole[1:]]),
        case("title-zoom", "2 Titles", "title with slow zoom (%g s)" % zoom,
             [sequence([clip("game", game, 0, zoom), clip("title", None, 0, zoom, "T1", **TITLE, effect="slow")], ("T1", "V1"))],
             [game], frames=[0, zoom / 2, zoom - 1 / 60]),
        case("rotation", "3 Effects", "rotation", [sequence([base(rot=7)])], [game], frames=whole),
        case("glow", "3 Effects", "glow", [sequence([base(effect="glow")])], [game], frames=whole),
        case("blur", "3 Effects", "blur", [sequence([base(effect="blur")])], [game], frames=whole),
        case("glitch", "3 Effects", "glitch", [sequence([base(effect="glitch")])], [game], frames=whole),
        # 0.1.45 takes one effect per clip, so the stack is three lanes.
        case("stack", "3 Effects", "glow, blur and glitch together, rotated",
             [sequence([base(effect="glitch"), clip("b", game, 0, s, "V2", effect="blur", scale=.7, rot=7, muted=True),
                        clip("c", game, 0, s, "V3", effect="glow", scale=.4, rot=-7, muted=True)], ("V3", "V2", "V1"))], [game], frames=whole),
        case("layers", "4 Four layers", "subject, captions, transition", [sequence(
            [clip("a", game, 0, s / 2), clip("b", game, s / 2, s / 2, at=.5, trans="cross", transDur=min(.5, s / 4)),
             clip("over", game, 0, s, "V2", scale=.3, x=30, y=-28, muted=True), clip("subject", "subject.png", 0, s, "V3", scale=.6, x=-25),
             *[clip("cap%d" % i, None, i * s / 4, s / 4, "T1", **{**CAPTION, "text": "Caption number %d" % (i + 1)}) for i in range(4)]],
            ("T1", "V3", "V2", "V1"))], [game, "subject.png"], frames=[0, *around(s / 2), s / 2 + min(.5, s / 4) / 2, end], preview="seek"),
    ]
    for name, label in (("uhd.mp4", "4K source"), ("phone-vfr.mp4", "phone, variable rate"), ("ntsc-2997.mp4", "29.97"), ("ntsc-5994.mp4", "59.94")):
        out.append(case("rate-" + name.split(".")[0], "5 Mixed footage", label, [sequence([clip("a", name, 0, s, fit="cover")])], [name],
                        sync=name != "phone-vfr.mp4", frames=[0, s / 2]))
    mixed = ["uhd.mp4", "phone-vfr.mp4", "ntsc-2997.mp4", "ntsc-5994.mp4"]
    each = s / len(mixed)
    out.append(case("rate-mixed", "5 Mixed footage", "all four in one timeline, last one at 2x",
                    [sequence([clip("m%d" % i, name, i * each, each, speed=2 if i == 3 else 1) for i, name in enumerate(mixed)])], mixed,
                    kind="webm", resolution=720, frames=[0, *around(each, 30.), *around(3 * each, 30.)], refuses="prores"))
    window = min(10., long_seconds / 3)
    marks = dict(start=0, middle=(long_seconds / 2) // 5 * 5, end=(long_seconds - window) // 5 * 5)
    if long_seconds < 60:
        marks = dict(start=0, end=long_seconds - window)
    for name, at in marks.items():
        out.append(case("long-" + name, "6 Long recording", "%g min, %g s at the %s" % (round(long_seconds / 60, 1), window, name),
                        [sequence([clip("a", "session.mp4", 0, long_seconds), clip("mic", "session-mic.m4a", 0, long_seconds, "A1")], ("V1", "A1"),
                                  inPt=at, outPt=at + window)], ["session.mp4", "session-mic.m4a"], resolution=480, sync=True, frames=[0]))

    def delivery(aspect):
        name = "out-" + aspect.replace(":", "x")
        intro = min(2., s / 2)
        return sequence([clip("intro", game, 0, intro), clip("title", None, 0, intro, "T1", **TITLE),
                         clip("rest", game, intro, s - intro, at=intro, fit="cover")], ("T1", "V1"), aspect, name)
    out.append(case("three-outputs", "7 One master, three outputs", "16:9, 9:16 and 1:1", [delivery(a) for a in ("16:9", "9:16", "1:1")],
                    [game], frames=[0, end], cancels=True))
    return out
