"""What a stream or a recording may capture: one resolved source, or a refusal with the reason.

``resolve(target)`` turns a choice into a Binding (a window's handle, process and start time) and
``still_there(binding)`` says whether it is still that window. The desktop is only ever the answer to an
explicit ``screen``. Start ffmpeg with ``wayland.popen``: it opens these inputs and checks again at every
start and reconnect.
"""
from __future__ import annotations

try:
    from ..capture import audio, command, feed, wayland, windows
except ImportError:  # imported as the top-level ``stream`` package (its tests)
    from capture import audio, command, feed, wayland, windows

SourceUnavailable = windows.SourceUnavailable
still_there = windows.still_there


def resolve(target) -> windows.Binding:
    """The Binding of a choice: "screen", "uefn", "fortnite", a binding id, a Binding, or
    {kind: screen|window|uefn|fortnite, window: binding id or title}. Raises SourceUnavailable."""
    if isinstance(target, windows.Binding):
        if not still_there(target):
            raise SourceUnavailable("The chosen window was closed. Pick a window again.")
        return target
    if isinstance(target, str):
        return windows.resolve("window", target) if target.startswith(windows.PREFIX) else windows.resolve(target)
    if not isinstance(target, dict):
        raise SourceUnavailable("Choose what to capture first.")
    kind = str(target.get("kind") or "")
    # A source that names a window, even an empty one, is a window and never the screen.
    if kind == "screen" and "window" in target:
        kind = "window"
    return windows.resolve(kind, target.get("window") or target.get("title") or "")


def choices() -> dict:
    """What can be captured now: open windows (id, title, app, size) and the sound this computer offers."""
    rows = []
    for b in windows.bindings():
        width, height = windows.size(b.hwnd)
        rows.append(dict(id=b.id, title=b.label, app=b.exe, width=width, height=height, minimized=windows.minimized(b.hwnd)))
    return dict(windows=rows, window_capture=windows.WINDOWS, sound=audio.available())


def inputs(target, fps, sound="auto") -> list:
    """ffmpeg input args for a source: the picture first, then its sound when there is any.

    sound: see capture/audio.py (auto, none, app, desktop, mic, joined by +). ``mix(args)`` gives the
    filter for one stereo mix; without sound it is "".
    """
    if isinstance(target, dict) and target.get("kind") == "window" and command.LINUX and wayland.is_wayland():
        return wayland.video_input(fps, wayland.WINDOW)  # the system's own picker chooses the window
    binding = resolve(target)
    if binding.kind == "window":
        picture = feed.window_input(binding, fps)
    else:
        picture = command.video_candidates("screen", "", fps)[-1]
    if not windows.WINDOWS:
        return picture
    tracks = audio.tracks(sound, binding.kind, binding.game)
    return picture + audio.input_args(tracks, binding.id if binding.kind == "window" else "",
                                      None if binding.kind == "window" else 0)


mix = audio.mix_graph
