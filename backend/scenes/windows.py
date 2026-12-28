"""One chosen window as a scene source, always through the binding Capture resolves: never by title alone.

Windows sends a picture of a window only when it changes. The relay repeats the newest one at the
scene's rate, so a window that stands still does not hold the scene up.
"""
from __future__ import annotations

import subprocess
import threading
import time

try:
    from ..stream import engine, program
except ImportError:
    from stream import engine, program


def _sources():
    try:
        try:
            from ..stream import sources
        except ImportError:
            from stream import sources
    except ImportError:
        raise ValueError("Streaming one window is not available here.") from None
    return sources


def _handle(binding) -> int:
    get = binding.get if isinstance(binding, dict) else lambda name: getattr(binding, name, None)
    return int(get("hwnd") or get("handle") or 0)


def choices() -> list[dict]:
    """The windows that can be picked, when Capture lists them."""
    try:
        return list(_sources().choices())
    except (AttributeError, OSError, ValueError):
        return []


def bind(target, fps):
    """(input args, still-there function) for the one window that was picked, or ValueError."""
    sources = _sources()
    binding = sources.resolve(target)
    if hasattr(sources, "video_args"):
        args = sources.video_args(binding, fps)
    else:
        handle = _handle(binding) if binding else 0
        if not handle:
            raise ValueError("The chosen window is gone. Pick it again.")
        args = ["-f", "lavfi", "-i", "gfxcapture=hwnd=%d:max_framerate=%d,hwdownload,format=bgra" % (handle, fps)]
    return args, lambda: bool(sources.still_there(binding))


class Relay:
    """The window drawn into its box, handed to the scene as a steady stream of raw frames."""

    def __init__(self, target, w, h, fps, fit, clear):
        args, self.there = bind(target, fps)
        self.w, self.h, self.fps = w, h, fps
        self.format = "yuva420p" if clear and fit == "contain" else "yuv420p"
        self.size = w * h * 3 // 2 + (w * h if self.format == "yuva420p" else 0)
        look = {"stretch": "scale=%d:%d" % (w, h),
                "cover": "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d" % (w, h, w, h)}.get(
            fit, "scale=%d:%d:force_original_aspect_ratio=decrease,format=yuva420p,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:black@%d"
            % (w, h, w, h, 0 if clear else 1))
        self.latest, self.stopping = None, threading.Event()
        self.door, self.address = program.listen()
        try:
            self.proc = subprocess.Popen(
                [engine.find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-nostdin", *args, "-vf",
                 look + ",scale=out_color_matrix=bt709:out_range=tv,format=" + self.format, "-an",
                 "-fps_mode", "passthrough", "-flush_packets", "1", "-f", "rawvideo", "pipe:1"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
                creationflags=program.LIVE_FLAGS)
        except OSError:
            self.door.close()
            raise ValueError("The window can't be captured.") from None
        self.threads = [threading.Thread(target=f, name="imk-stream-window", daemon=True) for f in (self._read, self._serve)]
        for t in self.threads:
            t.start()

    def args(self) -> list[str]:
        return ["-f", "rawvideo", "-pix_fmt", self.format, "-s", "%dx%d" % (self.w, self.h), "-r", str(self.fps),
                "-i", self.address]

    def ok(self) -> bool:
        """False as soon as the window, or its capture, is gone."""
        return self.proc.poll() is None and self.there()

    def _read(self):
        try:
            while not self.stopping.is_set():
                frame = bytearray(self.size)
                view, got = memoryview(frame), 0
                while got < self.size:
                    n = self.proc.stdout.readinto(view[got:])
                    if not n:
                        return
                    got += n
                self.latest = frame
        except (OSError, ValueError):
            pass
        finally:
            self.latest = None  # nothing of a window that is gone is kept

    def _serve(self):
        conn = program.accept(self.door, lambda: not self.stopping.is_set(), timeout=60)
        if conn is None:
            return
        with conn:
            began, n = None, 0
            try:
                while not self.stopping.is_set():
                    frame = self.latest
                    if frame is None:
                        if began is not None:
                            return
                        time.sleep(.005)
                        continue
                    began = began or time.monotonic()
                    conn.sendall(frame)
                    n += 1
                    wait = began + n / self.fps - time.monotonic()
                    if wait > 0:
                        time.sleep(wait)
                    elif wait < -1:
                        began, n = time.monotonic(), 0
            except OSError:
                pass

    def close(self):
        self.stopping.set()
        program.end(self.proc)
        for t in self.threads:
            t.join(5)
