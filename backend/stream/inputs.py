"""From what the person picked to what the program runs: scene specs and sound inputs."""
from __future__ import annotations

import os
import re
import subprocess
import time
import uuid

from . import engine, program

try:
    from ..capture import command as capture_command
except ImportError:
    from capture import command as capture_command

SOUND_KINDS = ("desktop", "app", "mic", "file")


def _compose():
    try:
        from ..scenes import compose
    except ImportError:
        from scenes import compose
    return compose


def scene(core, source, width, height, fps, overlay=None) -> dict:
    """The spec for a source choice: {kind: screen | window | scene | file | test, ...}."""
    source = dict(source or {"kind": "screen"})
    kind = source.get("kind")
    if kind == "scene":
        spec = _compose().saved(core, source.get("name") or source.get("id"), width, height, fps)
    elif kind == "window" or (kind == "screen" and "window" in source):
        only = dict(id="window", kind="window", window=source.get("window") or source.get("title") or "")
        spec = _compose().spec(dict(name="Window", sources=[only]), width, height, fps)
        if overlay:
            raise ValueError("Add the overlay to a scene to show it over a window.")
    elif kind == "screen" and not overlay:
        only = dict(id="screen", kind="screen", monitor=int(source.get("monitor") or 0))
        spec = _compose().spec(dict(name="Screen", sources=[only]), width, height, fps)
    elif kind == "file" and not overlay:
        only = dict(id="file", kind="video", path=source.get("path") or "")
        spec = _compose().spec(dict(name="File", color="#000000", sources=[only]), width, height, fps)
    else:
        spec = engine.simple_scene(source, width, height, fps, overlay)
    spec["remake"] = lambda: scene(core, source, width, height, fps, overlay)
    return spec


def privacy_scene(core, width, height, fps):
    """The saved privacy scene, or None: then the plain grey picture is shown."""
    return _compose().privacy(core, width, height, fps)


def clean_sounds(rows) -> list[dict]:
    """The sound inputs to keep, checked."""
    if not isinstance(rows, (list, tuple)) or len(rows) > 8:
        raise ValueError("audio is a list of up to 8 sound inputs.")
    out, seen = [], {"master", "scene"}
    for row in rows:
        kind = row.get("kind") if isinstance(row, dict) else None
        if kind not in SOUND_KINDS:
            raise ValueError("A sound input's kind is one of " + ", ".join(SOUND_KINDS) + ".")
        if kind == "file" and not os.path.isfile(str(row.get("path") or "")):
            raise ValueError("That sound file does not exist.")
        id = str(row.get("id") or kind)[:40]
        while id in seen:
            id = kind + "-" + uuid.uuid4().hex[:4]
        seen.add(id)
        kept = dict(id=id, kind=kind, label=str(row.get("label") or kind.title())[:60],
                    gain_db=max(-60.0, min(24.0, float(row.get("gain_db") or 0))), mute=bool(row.get("mute")),
                    delay_ms=max(0, min(2000, int(row.get("delay_ms") or 0))))
        kept.update({k: row[k] for k in ("device", "window", "path") if row.get(k)})
        out.append(kept)
    if sum(1 for r in out if r["kind"] == "desktop") and any(r["kind"] == "app" and not r["mute"] for r in out):
        raise ValueError("Desktop sound already holds the app's sound; pick one of them.")
    return out


def sounds(ffmpeg, rows) -> list:
    """Input objects for saved rows. One that this PC does not have keeps its row and says why."""
    out = []
    for row in rows:
        try:
            how = _open(ffmpeg, row)
            error = ""
        except (OSError, ValueError, RuntimeError) as exc:
            how, error = {}, str(exc)[:160]
        made = program.Input(ffmpeg, id=row["id"], label=row["label"], gain_db=row["gain_db"], mute=row["mute"],
                             delay_ms=row["delay_ms"], kind=row["kind"], mic=row["kind"] == "mic", **how)
        made.missing = error
        out.append(made)
    return out


def _open(ffmpeg, row) -> dict:
    kind = row["kind"]
    if kind == "file":
        return {"args": ["-re", "-stream_loop", "-1", "-i", row["path"]]}
    if kind == "mic" and row.get("device"):
        args = capture_command.audio_input("dshow:" + row["device"] if os.name == "nt" else row["device"], "")
        if args:
            return {"args": args}
    raise ValueError("This PC offers no %s sound here." % kind)


_mics: dict = {}


def parse_microphones(text) -> list[dict]:
    return [dict(device=n, label=n) for n in dict.fromkeys(re.findall(r'"([^"]+)" \(audio\)', text))]


def sound_choices() -> dict:
    """The microphones of this PC (asked again after 10 seconds, so a new one shows up)."""
    if os.name == "nt" and time.monotonic() - _mics.get("at", -99) > 10:
        try:
            text = subprocess.run([engine.find_ffmpeg(), "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
                                  creationflags=engine.NO_WINDOW).stderr
        except (OSError, RuntimeError, subprocess.SubprocessError):
            text = ""
        _mics.update(at=time.monotonic(), rows=parse_microphones(text))
    return dict(mic=_mics.get("rows", []))
