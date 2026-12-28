"""From what the person picked to what the program runs: scene specs and sound inputs."""
from __future__ import annotations

import os
import uuid

from . import engine, program, sources

audio = sources.audio
SOUND_KINDS = ("desktop", "app", "mic", "file")


def _compose():
    try:
        from ..scenes import compose
    except ImportError:
        from scenes import compose
    return compose


def _windows():
    try:
        from ..scenes import windows
    except ImportError:
        from scenes import windows
    return windows


def scene(core, source, width, height, fps, overlay=None) -> dict:
    """The spec for a source choice: {kind: screen | window | uefn | fortnite | scene | file | test, ...}."""
    source = dict(source or {"kind": "screen"})
    kind, compose = source.get("kind"), _compose()
    if kind == "scene":
        row = compose.find(core, source.get("id") or source.get("name"))
    elif kind in ("window", "uefn", "fortnite") or (kind == "screen" and "window" in source):
        # a choice that names a window, even an empty one, is a window and never the screen
        window = kind if kind in ("uefn", "fortnite") else source.get("window") or source.get("title") or ""
        row = dict(name="Window", sources=[dict(id="window", kind="window", window=window)])
    elif kind == "screen":
        row = dict(name="Screen", sources=[dict(id="screen", kind="screen", monitor=int(source.get("monitor") or 0))])
    elif kind == "file":
        row = dict(name="File", color="#000000", sources=[dict(id="file", kind="video", path=source.get("path") or "")])
    else:
        row = None
    if row is None:
        spec = engine.simple_scene(source, width, height, fps, overlay)
    else:
        if overlay:
            path = str(overlay.get("path") or "")
            still = path.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
            top = dict(id="overlay", kind="picture" if still else "video", path=path, w=0, h=0, mute=True,
                       x=int(overlay.get("x") or 0) / width, y=int(overlay.get("y") or 0) / height)
            row = dict(row, sources=[*row["sources"], top])
        spec = compose.spec(row, width, height, fps)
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


def rows_for(saved, spec) -> list[dict]:
    """The sound inputs while a scene is on. ``saved`` None: the sound of what the scene shows, its app for a
    window and the desktop for a screen; never a microphone, which has to be picked."""
    own = spec.get("own_sound") or []
    if saved is None:
        return clean_sounds(own) if audio.WINDOWS else []
    window = next((r["window"] for r in own if r["kind"] == "app"), "")
    return [dict(r, window=r.get("window") or window) if r["kind"] == "app" else r for r in saved]


def follow(show, saved):
    """Give the program its sounds, now and again with every scene."""
    def scene_changed(spec):
        show.set_sounds(sounds(show.ffmpeg, rows_for(saved, spec)))
    show.on_scene = scene_changed
    if show.feed:
        scene_changed(show.feed.spec)


def sounds(ffmpeg, rows) -> list:
    """Input objects for rows. One that this PC does not have keeps its row and says why."""
    out = []
    for row in rows:
        try:
            how, error = _open(row), ""
        except (OSError, ValueError, RuntimeError) as exc:
            how, error = {}, str(exc)[:160]
        made = program.Input(ffmpeg, id=row["id"], label=row["label"], gain_db=row["gain_db"], mute=row["mute"],
                             delay_ms=row["delay_ms"], kind=row["kind"], mic=row["kind"] == "mic", **how)
        made.missing, made.row = error, row
        out.append(made)
    return out


def _open(row) -> dict:
    kind = row["kind"]
    if kind == "file":
        return {"args": ["-re", "-stream_loop", "-1", "-i", row["path"]]}
    if not audio.WINDOWS:
        raise ValueError("This computer offers no %s sound here." % kind)
    if kind == "app":
        if not audio.app_sound_available():
            raise ValueError(audio.NO_APP)
        if not row.get("window"):
            raise ValueError("App sound needs a window in the scene.")
        binding = _windows().resolve(row["window"])
        return {"listen": lambda push: audio.Listener("app", "", binding.pid, push),
                "there": lambda: sources.still_there(binding)}
    device = row.get("device") or ""
    return {"listen": lambda push: audio.Listener(kind, device if kind == "mic" else "", 0, push)}


def sound_choices() -> dict:
    """The sound this PC offers: app, desktop, mics [{id, name}] and why something is missing."""
    return audio.available()
