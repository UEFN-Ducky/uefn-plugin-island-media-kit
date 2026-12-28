"""Saved live scenes and the ffmpeg graph that draws one.

A scene is {id, name, kind, color, sources: [...], levels}; sources are drawn bottom to top. Places and
sizes are fractions of the picture (0..1), so a scene fits every preset. Live inputs open last (one that
waits for others to open falls behind by that long) and run a little ahead of the scene's own clock, so
a 30 fps camera does not hold up a 60 fps scene.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

try:
    from ..capture import command as capture_command, wayland
    from ..stream import engine
except ImportError:
    from capture import command as capture_command, wayland
    from stream import engine

DOC = "scenes.list"
KINDS = ("live", "start", "break", "end", "privacy")
SOURCES = ("window", "screen", "camera", "picture", "video", "text", "browser")
SAFE = ("picture", "video", "text")  # all a privacy scene may hold: nothing live
FITS = ("contain", "cover", "stretch")
MOST = 12
AHEAD = .25  # seconds a video file is read ahead of time, so its sound is here before its picture
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def defaults() -> list[dict]:
    """The scenes everyone starts with; stored once one is changed."""
    def words(text, **more):
        return dict(id="text", kind="text", text=text, x=.5, y=.5, size=.09, color="#ffffff", align="center", **more)
    return [
        dict(id="live", name="Live", kind="live", sources=[dict(id="screen", kind="screen")]),
        dict(id="start", name="Starting soon", kind="start", sources=[words("Starting soon\n{countdown}", countdown_s=300)]),
        dict(id="break", name="Break", kind="break", sources=[words("Back in a moment")]),
        dict(id="end", name="End", kind="end", sources=[words("Thanks for watching")]),
        dict(id="privacy", name="Privacy", kind="privacy", sources=[words("One moment please")]),
    ]


def _number(row, key, default, low, high):
    value = row.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(key + " is a number.")
    return round(max(low, min(high, float(value))), 5)


def clean_source(row) -> dict:
    if not isinstance(row, dict) or row.get("kind") not in SOURCES:
        raise ValueError("A source's kind is one of " + ", ".join(SOURCES) + ".")
    kind = row["kind"]
    on = row.get("on")
    out = dict(id=str(row.get("id") or kind + "-" + uuid.uuid4().hex[:4])[:40], kind=kind,
               name=str(row.get("name") or "")[:60],
               on=bool(on) if on is not None else kind != "browser",  # a web page only when asked for
               x=_number(row, "x", 0, -2, 3), y=_number(row, "y", 0, -2, 3), opacity=_number(row, "opacity", 1, 0, 1))
    if kind == "text":
        if not str(row.get("text") or "").strip():
            raise ValueError("A text source needs its text.")
        out.update(text=str(row["text"])[:500], size=_number(row, "size", .06, .01, .5),
                   color=str(row.get("color") or "#ffffff"), align="center" if row.get("align") == "center" else "left",
                   box=bool(row.get("box")), countdown_s=int(_number(row, "countdown_s", 0, 0, 86400)))
        if not _COLOR.match(out["color"]):
            raise ValueError("A colour is written like #1a2b3c.")
        if row.get("font"):
            if not os.path.isfile(str(row["font"])):
                raise ValueError("That font file does not exist.")
            out["font"] = str(row["font"])
        return out
    out.update(w=_number(row, "w", 1, 0, 3), h=_number(row, "h", 1, 0, 3),
               fit=row.get("fit") if row.get("fit") in FITS else "contain", mirror=bool(row.get("mirror")))
    if kind in ("picture", "video"):
        if not os.path.isfile(str(row.get("path") or "")):
            raise ValueError("That %s file does not exist." % kind)
        out.update(path=str(row["path"]))
        if kind == "video":
            out.update(mute=bool(row.get("mute")), gain_db=_number(row, "gain_db", 0, -60, 24))
    elif kind == "camera":
        if not str(row.get("device") or "").strip():
            raise ValueError("Pick a camera.")
        out.update(device=str(row["device"])[:200])
    elif kind == "window":
        if not row.get("window"):
            raise ValueError("Pick the window to stream.")
        out.update(window=row["window"])
    elif kind == "screen":
        out.update(monitor=int(_number(row, "monitor", 0, 0, 15)))
    elif kind == "browser":
        address = str(row.get("url") or "").strip()
        local = os.path.isfile(address)
        if not local and not re.match(r"(?i)^https?://[^\s\"']+$", address):
            raise ValueError("A web page needs an http(s) address or an HTML file.")
        out.update(url=address, network=bool(row.get("network")), refresh_s=_number(row, "refresh_s", 10, 2, 3600))
        if not local and not out["network"]:
            raise ValueError("Allow the network for this web page first (network: true), or use an HTML file.")
    return out


def clean_scene(row) -> dict:
    if not isinstance(row, dict):
        raise ValueError("A scene is an object with a name and its sources.")
    name, kind = str(row.get("name") or "").strip()[:60], row.get("kind") or "live"
    if not name:
        raise ValueError("Give the scene a name.")
    if kind not in KINDS:
        raise ValueError("A scene's kind is one of " + ", ".join(KINDS) + ".")
    rows = row.get("sources") or []
    if not isinstance(rows, (list, tuple)) or len(rows) > MOST:
        raise ValueError("A scene holds up to %d sources." % MOST)
    sources, seen = [clean_source(s) for s in rows], set()
    for s in sources:
        while s["id"] in seen:
            s["id"] = s["kind"] + "-" + uuid.uuid4().hex[:4]
        seen.add(s["id"])
    if kind == "privacy" and any(s["kind"] not in SAFE for s in sources):
        raise ValueError("A privacy scene holds pictures, videos and text only, nothing live.")
    color = str(row.get("color") or "#14161a")
    if not _COLOR.match(color):
        raise ValueError("A colour is written like #1a2b3c.")
    levels = {str(k)[:40]: dict(mute=bool(v.get("mute")), gain_db=_number(v, "gain_db", 0, -60, 24))
              for k, v in dict(row.get("levels") or {}).items() if isinstance(v, dict)}
    return dict(id=str(row.get("id") or uuid.uuid4().hex[:8])[:40], name=name, kind=kind, color=color,
                sources=sources, levels=levels)


# ── saved scenes ──
def scenes(core) -> list[dict]:
    rows = core.data.get(DOC)
    return [dict(r) for r in rows] if isinstance(rows, list) and rows else defaults()


def find(core, name) -> dict:
    wanted = str(name or "").strip().lower()
    rows = scenes(core)
    row = next((r for r in rows if r["id"].lower() == wanted), None) or \
        next((r for r in rows if r["name"].lower() == wanted), None)
    if row is None:
        raise ValueError("No scene named %s. There are: %s." % (name or "(empty)", ", ".join(r["name"] for r in rows)))
    return row


def saved(core, name, width, height, fps) -> dict:
    return spec(find(core, name), width, height, fps)


def privacy(core, width, height, fps):
    row = next((r for r in scenes(core) if r["kind"] == "privacy"), None)
    return spec(row, width, height, fps) if row else None


# ── drawing ──
def _quote(path) -> str:
    """A file path as a filter option value."""
    return "'" + str(path).replace("\\", "/").replace("'", "'\\\\\\''").replace(":", "\\:") + "'"


def _font(source) -> str:
    fonts = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts")
    for path in (source.get("font"), os.path.join(fonts, "segoeuib.ttf"), os.path.join(fonts, "arialbd.ttf"),
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if path and os.path.isfile(path):
            return "fontfile=" + _quote(path)
    return "font=Sans"


_desktop: dict = {}


def screen_args(fps, monitor=0) -> list[str]:
    """The whole screen, on the GPU when that works here."""
    if os.name != "nt" or sys.platform != "win32":
        if monitor and not wayland.is_wayland():
            raise ValueError("Only the main screen can be streamed here.")
        return capture_command.video_candidates("screen", "", fps)[0]
    fast = ["-f", "lavfi", "-i", "ddagrab=framerate=%d:output_idx=%d,hwdownload,format=bgra" % (fps, monitor)]
    if monitor not in _desktop:
        try:
            _desktop[monitor] = subprocess.run(
                [engine.find_ffmpeg(), "-hide_banner", "-loglevel", "error", *fast, "-frames:v", "1", "-f", "null", "-"],
                capture_output=True, timeout=10, creationflags=engine.NO_WINDOW).returncode == 0
        except (OSError, subprocess.SubprocessError):
            _desktop[monitor] = False
    if _desktop[monitor]:
        return fast
    if monitor:
        raise ValueError("Screen %d can't be captured." % (monitor + 1))
    return ["-f", "gdigrab", "-framerate", str(fps), "-i", "desktop"]


def camera_args(device) -> list[str]:
    if sys.platform == "win32":
        return ["-f", "dshow", "-rtbufsize", "256M", "-i", "video=" + device]
    if sys.platform == "darwin":
        return ["-f", "avfoundation", "-framerate", "30", "-i", device + ":none"]
    return ["-f", "v4l2", "-i", device]


def spec(scene, width, height, fps) -> dict:
    """What the program needs to run this scene. Raises ValueError when a source can't be used."""
    folder = tempfile.mkdtemp(prefix="imk-scene-")
    closers = [lambda: shutil.rmtree(folder, ignore_errors=True)]

    def close():
        for step in reversed(closers):
            try:
                step()
            except OSError:
                pass
    try:
        made = _spec(scene, int(width), int(height), int(fps), folder, closers)
    except BaseException:
        close()
        raise
    return dict(made, close=close)


def _spec(scene, width, height, fps, folder, closers):
    args = ["-re", "-readrate_initial_burst", "0.05", "-f", "lavfi", "-i", "color=c=0x%s:s=%dx%d:r=%d" % (
        str(scene.get("color") or "#14161a")[1:], width, height, fps)]
    chains, count, last = ["[0:v]settb=1/1000000,format=yuv420p[p0]"], 1, "p0"
    opening = []  # (order, place of its number in the graph, args)
    watches, exclusive, sounds, heard = [], [], [], []
    for n, raw in enumerate(scene.get("sources") or [], 1):
        s = dict(clean_source(raw))
        if not s["on"]:
            continue
        kind, out = s["kind"], "p%d" % n
        if kind == "text":
            chains.append("[%s]%s[%s]" % (last, _words(s, height, folder, n), out))
            last = out
            continue
        lead = 0.0
        if kind == "picture":
            more = ["-i", s["path"]]
        elif kind == "video":
            more = (["-c:v", "libvpx-vp9"] if s["path"].lower().endswith(".webm") else []) + [
                "-thread_type", "slice",  # frame threads hold back a dozen paced frames after every loop
                "-re", "-readrate_initial_burst", str(AHEAD), "-stream_loop", "-1", "-i", s["path"]]
        elif kind == "camera":
            more, lead = camera_args(s["device"]), .08
            exclusive.append("camera:" + s["device"])
        elif kind == "screen":
            more, lead = screen_args(fps, s["monitor"]), 2.5 / fps
            heard = [dict(kind="desktop", label="Desktop")]  # holds every app's sound already
        elif kind == "window":
            from . import windows
            relay = windows.Relay(s["window"], max(16, round(s["w"] * width) // 2 * 2),
                                  max(16, round(s["h"] * height) // 2 * 2), fps, s["fit"], clear=last != "p0" or s["w"] < 1)
            closers.append(relay.close)
            watches.append(relay.ok)
            if not any(h["kind"] == "desktop" for h in heard):
                heard.append(dict(kind="app", label="Game" if relay.binding.game else "App", window=relay.binding.id))
            more, lead = relay.args(), 2.5 / fps
        else:
            from . import browser
            page = browser.Page(s, max(16, round(s["w"] * width)), max(16, round(s["h"] * height)), folder)
            closers.append(page.close)
            more, lead = page.args(), 2.5 / browser.RATE
        opening.append(({"picture": 0, "video": 1, "browser": 2, "camera": 3}.get(kind, 4), n, more))
        # each source leads by a little: its next frame is then already here when the scene draws
        when = "settb=1/1000000,setpts=PTS+%d" % int(lead * 1_000_000)
        bw, bh = round(s["w"] * width) // 2 * 2, round(s["h"] * height) // 2 * 2
        steps = [when]
        if s["mirror"]:
            steps.append("hflip")
        if bw and bh:
            if s["fit"] == "stretch":
                steps.append("scale=%d:%d" % (bw, bh))
            elif s["fit"] == "cover":
                steps.append("scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (bw, bh, bw, bh))
            else:
                steps.append("scale=%d:%d:force_original_aspect_ratio=decrease" % (bw, bh))
        steps.append("format=yuva420p,scale=out_color_matrix=bt709:out_range=tv")
        if s["opacity"] < 1:
            steps.append("colorchannelmixer=aa=%.4f" % s["opacity"])
        left, top = round(s["x"] * width), round(s["y"] * height)
        chains.append("[@%d:v]%s[s%d]" % (n, ",".join(steps), n))
        place = "%d+(%d-w)/2:%d+(%d-h)/2" % (left, bw, top, bh) if bw and bh else "%d:%d" % (left, top)
        chains.append("[%s][s%d]overlay=%s:eof_action=repeat[%s]" % (last, n, place, out))
        if kind == "video" and not s["mute"] and engine._has_sound(s["path"]):
            # async keeps the sound's own times: a loop's sound is shorter or longer than its picture
            chains.append("[@%d:a:0]aresample=48000:async=1000:first_pts=0,aformat=channel_layouts=stereo,volume=%.2fdB[a%d]" % (n, s["gain_db"], n))
            sounds.append("[a%d]" % n)
        last = out
    for _order, n, more in sorted(opening, key=lambda o: o[:2]):
        chains = [re.sub(r"^\[@%d:" % n, "[%d:" % count, c) for c in chains]
        args, count = args + more, count + more.count("-i")
    chains.append("[%s]setsar=1,format=yuv420p[v]" % last)
    audio = None
    if len(sounds) == 1:
        audio = sounds[0]
    elif sounds:
        chains.append("%samix=inputs=%d:normalize=0[a]" % ("".join(sounds), len(sounds)))
        audio = "[a]"
    return dict(name=scene.get("name") or "", inputs=args, graph=";".join(chains), audio=audio,
                exclusive=exclusive, own_sound=heard, levels=scene.get("levels") or {},
                watch=(lambda: all(w() for w in watches)) if watches else None)


def _words(s, height, folder, n) -> str:
    """drawtext reads the words from a file, so any text is safe."""
    text = s["text"].replace("\\", "\\\\").replace("%", "\\%")
    left = "max(0,%d-t)" % s["countdown_s"]
    text = text.replace("{countdown}", "%%{eif:trunc(%s/60):d}:%%{eif:mod(trunc(%s),60):d:2}" % (left, left)
                        if s["countdown_s"] else "")
    path = os.path.join(folder, "text%d.txt" % n)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.strip("\n"))
    size, x, y = max(8, round(s["size"] * height)), s["x"], s["y"]
    place = "x=w*%g-text_w/2:y=h*%g-text_h/2:text_align=C" % (x, y) if s["align"] == "center" else "x=w*%g:y=h*%g" % (x, y)
    box = ":box=1:boxcolor=black@%.3f:boxborderw=%d" % (.55 * s["opacity"], max(4, size // 4)) if s["box"] else ""
    return "drawtext=%s:textfile=%s:fontsize=%d:fontcolor=0x%s@%.3f:line_spacing=%d:%s%s" % (
        _font(s), _quote(path), size, s["color"][1:], s["opacity"], size // 5, place, box)
