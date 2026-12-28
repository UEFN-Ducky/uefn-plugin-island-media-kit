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


def clean_levels(levels) -> dict:
    """{sound id: {gain_db, mute, delay_ms}} with only what was given, checked."""
    if levels is not None and not isinstance(levels, dict):
        raise ValueError("levels is {sound id: {gain_db, mute, delay_ms}}.")
    out = {}
    for id, row in (levels or {}).items():
        if not isinstance(row, dict):
            raise ValueError("levels is {sound id: {gain_db, mute, delay_ms}}.")
        kept = {}
        if row.get("gain_db") is not None:
            kept["gain_db"] = max(-60.0, min(24.0, float(row["gain_db"])))
        if row.get("mute") is not None:
            kept["mute"] = bool(row["mute"])
        if row.get("delay_ms") is not None:
            kept["delay_ms"] = max(0, min(2000, int(row["delay_ms"])))
        out[str(id)[:80]] = kept
    return out


def remember(options, sound, scene, given) -> None:
    """Write a changed level into the options for the next stream. ``given``: the names that were changed.
    A mute is kept for microphones only: a stream must not start silent because of last week."""
    kept = {name: sound[name] for name in given if name != "mute" or sound["kind"] == "mic"}
    mic = options.get("mic")
    if sound["id"] == "mic" and mic is not None:
        mic.update({("muted" if name == "mute" else name): value for name, value in kept.items()})
    elif kept:
        key = "scene:" + scene if sound["id"] == "scene" else sound["id"]
        options["levels"][key] = dict(options["levels"].get(key) or {}, **kept)


def forget_once(show, ids, names) -> None:
    """The person changed these while the program runs: the start call's values no longer win."""
    for id in ids:
        for name in names:
            show.once.get(id, {}).pop(name, None)


def rows_for(options, spec, once=None) -> list[dict]:
    """The sound inputs while a scene is on. ``audio`` None: the sound of what the scene shows, its app for a
    window and the desktop for a screen; never a microphone, which has to be picked (``mic``). Saved
    ``levels`` go over that, and ``once``, the start call's own, over everything."""
    own, saved, mic = spec.get("own_sound") or [], options.get("audio"), options.get("mic")
    if saved is None:
        rows = clean_sounds(own) if audio.WINDOWS else []
    else:
        window = next((r["window"] for r in own if r["kind"] == "app"), "")
        rows = [dict(r, window=r.get("window") or window) if r["kind"] == "app" else r for r in saved]
    game = float(options.get("game_gain_db") or 0)
    rows = [dict(r, gain_db=r["gain_db"] + game) if r["kind"] in ("app", "desktop") else r for r in rows]
    if mic is not None:
        rows = [r for r in rows if r["kind"] != "mic"]
        if mic.get("on"):
            rows += clean_sounds([dict(id="mic", kind="mic", label="Mic", device=mic.get("device"),
                                       gain_db=mic.get("gain_db"), mute=mic.get("muted"), delay_ms=mic.get("delay_ms"))])
    levels = options.get("levels") or {}
    return [{**r, **(levels.get(r["id"]) or {}), **((once or {}).get(r["id"]) or {})} for r in rows]


def starts_muted(options, show=None) -> list[str]:
    """The ids of the sounds a stream starts muted with."""
    rows = rows_for(options, (show.spec if show else None) or {}, show.once if show else None)
    more = [id for id, row in (show.once if show else {}).items() if row.get("mute") and id in ("master", "scene")]
    return [r["id"] for r in rows if r["mute"]] + more


def follow(show, options, once=None):
    """Give the program its sounds and levels, now and again with every scene. ``once``: levels for this
    program only (None keeps the ones it has)."""
    if once is not None:
        show.once = once
    saved = options.get("levels") or {}
    show.set_levels({id: dict(saved.get(id) or {}, **show.once.get(id, {})) for id in {*saved, *show.once}})

    def scene_changed(spec):
        show.set_sounds(sounds(show.ffmpeg, rows_for(options, spec, show.once)))
    show.on_scene = scene_changed
    if show.spec:
        scene_changed(show.spec)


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
